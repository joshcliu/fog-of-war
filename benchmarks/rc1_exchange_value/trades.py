"""Postgame census of equal trades available to a side with a sustained material lead."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip,json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.submission_composition.study import read,save,sha

UNITS=(0,1,3,3,5,9,0)
SIDES=("white","black")
ID="local-rc1-exchange-census-2026-11-19-v1"

def material(board):
    return sum(UNITS[k]*(len(board.pieces(k,True))-len(board.pieces(k,False))) for k in range(1,6))

def safe(board,move,reps):
    board.push(move)
    key=referee.position_key(board);reps[key]+=1
    outcome=referee.outcome(board,reps)
    mover_color=not board.turn
    loser="0-1" if mover_color else "1-0"
    survived=outcome is None or outcome[0]!=loser
    reps[key]-=1;board.pop()
    return survived,outcome

def opportunities(board,menu,reps):
    trades={}
    for m in menu:
        victim=board.piece_type_at(m.to_square)
        if victim not in (2,3,4,5) or UNITS[board.piece_type_at(m.from_square)]!=UNITS[victim]:
            continue
        if not board.is_capture(m) or safe(board,m,reps)[1] is not None:continue
        board.push(m)
        key=referee.position_key(board);reps[key]+=1
        replies=[r.uci() for r in referee.fow_moves(board) if r.to_square==m.to_square and board.is_capture(r)
                 and r.promotion is None and safe(board,r,reps)[0]]
        reps[key]-=1;board.pop()
        if replies:trades[m.uci()]=sorted(replies)
    if not trades:return {}
    return trades if any(not board.is_capture(q) and not q.promotion and safe(board,q,reps)[0] for q in menu) else {}


def analyze(item):
    path,sides,expected=item
    assert sha(path)==expected
    with gzip.open(path,"rt") as f:g=json.load(f)
    board=referee.FowBoard(); rep=Counter({referee.position_key(board):1})
    history=[];rows={s:dict(firstLead=None,offers=[]) for s in sides}
    for i,frame in enumerate(g["frames"]):
        assert i==frame["ply"]
        visible=frame["board"]
        assert "".join(p.symbol() if (p:=board.piece_at(k)) else "-" for k in range(64))==visible
        history.append(material(board))
        if i==len(g["frames"])-1:break
        next_frame=g["frames"][i+1]
        action=board.parse_uci(next_frame["move"]);menu=list(referee.fow_moves(board));assert action in menu
        side=SIDES[i%2]
        if side in rows:
            assert referee.observation(board,board.turn)==frame[side]
            sign=1 if board.turn else -1
            if len(history)>=5 and all(sign*d>=3 for d in history[-5:]):
                if rows[side]["firstLead"] is None:rows[side]["firstLead"]=dict(ply=i,lead=sign*history[-1])
                trades=opportunities(board,menu,rep)
                if trades:
                    a=action.uci()
                    reply=g["frames"][i+2]["move"] if i+2<len(g["frames"]) else None
                    rows[side]["offers"].append(dict(ply=i,lead=sign*history[-1],move=a,offers=trades,
                                chose=a in trades,recaptured=reply in trades.get(a,[]),reply=reply))
        board.push(action);rep[referee.position_key(board)]+=1
    outcome=referee.outcome(board,rep)
    if g.get("failedSide"):
        assert outcome is None and g["result"]==("0-1" if g["failedSide"]=="white" else "1-0")
    else:
        assert outcome==(g["result"],g["reason"])
    for side,r in rows.items():
        r.update(side=side,role=g[side],path=str(path.relative_to(ROOT)),sha=expected,game=g["id"],
                 points=.5 if g["result"]=="1/2-1/2" else float((g["result"]=="1-0")==(side=="white")),
                 reason=g["reason"],failed=g.get("failedSide"))
    return list(rows.values())


def summarize(rows):
    ahead=[r for r in rows if r["firstLead"]]
    offers=[r for r in ahead if r["offers"]];chosen=[r for r in offers if r["offers"][0]["chose"]]
    def stats(rs):return dict(games=len(rs),points=sum(r["points"] for r in rs),losses=sum(r["points"]==0 for r in rs))
    return dict(all=stats(rows),lead=stats(ahead),option=stats(offers),took=stats(chosen),
                recaptured=sum(r["offers"][0]["recaptured"] for r in chosen),
                declined=stats([r for r in offers if not r["offers"][0]["chose"]]))


def run():
    out=ROOT/"results"/ID;out.mkdir(exist_ok=False)
    save(out/"protocol.json",read(ROOT/"benchmarks/plans"/(ID+".json")))
    by_panel={}
    for panel in ("population","replication"):
        audited=read(ROOT/f"results/local-rc1-historical-{panel}-review-2026-11-19.json")["games"]
        base=ROOT/f"results/sketch5-rc1-historical-{panel}-2026-11-19-v1/match"
        jobs=[(base/r["id"]/"replay.json.gz",[r["color"]],r["replay"]) for r in audited if r["arm"]=="reserve"]
        assert len(jobs)==72
        with ProcessPoolExecutor(4) as pool:
            rows=[r for record in pool.map(analyze,jobs) for r in record]
        save(out/(panel+".json"),rows);by_panel[panel]=summarize(rows)
    save(out/"summary.json",by_panel);print(json.dumps(by_panel))


if __name__=="__main__":
    run()
