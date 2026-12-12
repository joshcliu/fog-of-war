"""Audit first material deficits and delayed recaptures on the sealed arena roster."""
from collections import Counter
from hashlib import sha256
from statistics import median
import sys
from benchmarks.arena_v7_material.collect import OUT, ROOT, TEAM, read, save
from benchmarks.compute_slot import compute_slot
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import chess
import referee

VALUE = dict(p=1,n=3,b=3,r=5,q=9,k=0)
RESULT = {"1-0":1, "1/2-1/2":.5, "0-1":0}

def board_value(diagram, white):
    return (1 if white else -1)*sum((1 if s.isupper() else -1)*VALUE[s.lower()] for s in diagram if s != "-")

def update_deficits(values, white, threshold, replies):
    """Mark only ongoing positions. Confirmation has to return to the threshold on every intervening ply."""
    first = None
    own_replies = 0
    for i, balance in enumerate(values[:-1]):
        if balance > -threshold:
            first,own_replies=None,0
            continue
        if first is None: first=i
        elif (i%2==1)==white: own_replies+=1
        if own_replies>=replies: return dict(start=first,confirmed=i,balance=balance)
    return None

def piece_swings(moves, values, white):
    # Coalesce successive captures on the same square, including our initiating capture.
    runs=[]
    for m in moves:
        if not m["capture"]: continue
        if runs and m["ply"]==runs[-1][-1]["ply"]+1 and m["to"]==runs[-1][-1]["to"]:
            runs[-1].append(m)
        else: runs.append([m])
    events=[]
    for chain in runs:
        victims=[m for m in chain if not m["own"] and m["capture"] in "nbrq"]
        if not victims:continue
        start,end=chain[0]["ply"],chain[-1]["ply"]
        base=values[start-1]
        if base-values[end]<3:continue
        # Give us two own turns after the complete exchange to regain material anywhere.
        turns=0
        for i in range(end,len(values)-1):
            if values[i]>base-3: break
            if i>end and ((i%2==1)==white): turns+=1
            if turns==2:
                events.append(dict(start=start,exchangeEnd=end,confirmed=i,before=base,
                                   balance=values[i],pieces=[m['capture'] for m in victims],
                                   line=[m["move"] for m in chain]))
                break
    return events

def trajectory(ref):
    game=read(OUT/"replays"/(ref["id"]+".json"))
    white=game["whitePlayerId"]==TEAM
    side="white" if white else "black"
    points=RESULT[game["result"]] if white else 1-RESULT[game["result"]]
    board=referee.FowBoard(); reps=Counter([referee.position_key(board)])
    moves=[];values=[]
    for i,f in enumerate(game["frames"]):
        assert f["ply"]==i
        if i:
            move=board.parse_uci(f["move"])
            capture=board.piece_at(move.to_square)
            if board.is_en_passant(move): capture=chess.Piece(chess.PAWN,not board.turn)
            moves.append(dict(ply=i,move=f["move"],own=board.turn==white,to=chess.square_name(move.to_square),
                              capture=capture.symbol().lower() if capture else None))
            board.push(move)
            reps[referee.position_key(board)]+=1
        diagram="".join(p.symbol() if (p:=board.piece_at(s)) else "-" for s in chess.SQUARES)
        assert f["board"]==diagram
        values.append(board_value(diagram,white))
    assert values[0]==0 and ref["plies"]==len(values)-1
    observed=referee.outcome(board,reps)
    assert (game["result"],game["reason"])==observed
    events={f"{v}/{n}":update_deficits(values,white,v,n) for v in (1,3,5,9) for n in (0,1,2,4)}
    for e in events.values():
        if e:
            t=e["confirmed"]
            e.update(regainedEven=any(b>=0 for b in values[t+1:]),pliesToEnd=len(values)-1-t)
    piece=piece_swings(moves,values,white)
    return dict(id=ref["id"],color=side,opponent=ref["black" if white else "white"],points=points,
                opponentVersion=ref[("black" if white else "white")+"Version"],reason=ref["reason"],
                plies=len(values)-1,material=values,events=events,piece=piece)

def counts(items):
    return dict(n=len(items),wins=sum(i["points"]==1 for i in items),draws=sum(i["points"]==.5 for i in items),
                losses=sum(i["points"]==0 for i in items))

def summarize(games):
    by_event={}
    for key in games[0]["events"]:
        hit=[g for g in games if g["events"][key]]
        regain=[g for g in hit if g["events"][key]["regainedEven"]]
        early=[g for g in hit if g["events"][key]["pliesToEnd"]>=10]
        by_event[key]=dict(hit=counts(hit),miss=counts([g for g in games if not g["events"][key]]),
                           regained=counts(regain),early=counts(early),
                           medianRemainingPlies=median(g["events"][key]["pliesToEnd"] for g in hit) if hit else None,
                           colors={c:counts([g for g in hit if g["color"]==c]) for c in ("white","black")})
    landmarks={}
    for k in (10,20,30,40):
        cats={"down3":[],"smallerGap":[],"up3":[]}
        for g in games:
            i=2*(k-1)+int(g["color"]=="black")
            if i>=g["plies"]:continue
            balance=g["material"][i]
            cats["down3" if balance<=-3 else "up3" if balance>=3 else "smallerGap"].append(g)
        landmarks[k]={c:counts(v) for c,v in cats.items()}
    piece=[g for g in games if g["piece"]]
    return dict(overall=counts(games),terminals=Counter(g["reason"] for g in games),events=by_event,
                landmarks=landmarks,netPieceLoss=counts(piece),
                firstPieceLossWhileLevelOrAhead=counts([g for g in piece if g["piece"][0]["balance"]>=0]),
                firstPieceLossWhileDown3=counts([g for g in piece if g["piece"][0]["balance"]<=-3]),
                touchedOnly=counts([g for g in games if g["events"]["3/0"] and not g["events"]["3/2"]]),
                opponents={o:dict(all=counts([g for g in games if g["opponent"]==o]),
                                  down3=counts([g for g in games if g["opponent"]==o and g["events"]["3/2"]]))
                           for o in sorted({g["opponent"] for g in games})})
def main():
    manifest=read(OUT/"manifest.json")
    roster=read(OUT/"roster.json")
    assert set(roster["eligible"])=={r["id"] for r in manifest["files"]}
    for r in manifest["files"]:
        assert sha256((OUT/"replays"/(r["id"]+".json")).read_bytes()).hexdigest()==r["sha256"]
    games=[trajectory(g) for g in roster["all"] if g["id"] in roster["eligible"]]
    save(OUT/"trajectories.json",games)
    summary=summarize(games)
    save(OUT/"summary.json",summary)
    print(summary["overall"],summary["events"]["3/2"])
if __name__=="__main__":
    with compute_slot("audit arena v7 material trajectories"):main()

