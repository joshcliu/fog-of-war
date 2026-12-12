"""Characterize terminal losses and clock pressure in all completed ordinary-v7 field games."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import chess
import referee

FIELD=ROOT/"results/sketch5-v7-opening-credit-field-2026-11-22-v1"


def load(path):
    return json.loads(path.read_bytes())


def public_after_own_move(view, move):
    # Only the player's 64-square view and their legal candidate move enter this projection.
    cells=list(view)
    start,end=move.from_square,move.to_square
    own=cells[start]
    assert own.lower() in 'pnbrqk'
    delta=end-start
    if own.lower()=='p' and cells[end]=='-' and start%8 != end%8:
        cells[end+(-8 if own.isupper() else 8)]='-'
    if own.lower()=='k' and abs(delta)==2:
        corner=start//8*8+(7 if delta>0 else 0)
        cells[(start+end)//2]=cells[corner]
        cells[corner]='-'
    if own.lower() in 'rbq' or (own.lower()=='p' and abs(delta)==16):
        for square in chess.scan_forward(chess.between(start,end)):
            cells[square]='-'
    cells[start]='-'
    cells[end]=chess.piece_symbol(move.promotion) if move.promotion else own
    if own.isupper():
        cells[end]=cells[end].upper()
    return cells,own.isupper()


def certified_attackers(view,move):
    cells,white=public_after_own_move(view,move)
    king=cells.index('K' if white else 'k')
    attackers=[]
    for sq,unit in enumerate(cells):
        if unit in '?-' or unit.isupper()==white:
            continue
        kind=unit.lower()
        rank=abs(king//8-sq//8)
        file=abs(king%8-sq%8)
        if kind=='p':
            hit=file==1 and king//8-sq//8==(1 if unit.isupper() else -1)
        elif kind=='k':
            hit=max(rank,file)==1
        elif kind=='n':
            hit=sorted((rank,file))==[1,2]
        else:
            ray=(rank==file and kind in 'bq') or (min(rank,file)==0 and kind in 'rq')
            hit=ray and all(cells[mid]=='-' for mid in chess.scan_forward(chess.between(sq,king)))
        if hit:
            attackers.append(sq)
    return attackers


def loser_case(folder,game,rows,spec):
    side=spec["color"]
    white=side=="white"
    frames=game["frames"]
    assert game["reason"]=="King capturable" and (len(frames)-2)%2 == int(not white)
    board=referee.FowBoard()
    for frame in frames[1:-1]:
        board.push_uci(frame["move"])
    assert board.turn==white and referee.observation(board,white)==frames[-2][side]
    view=frames[-2][side]
    last=chess.Move.from_uci(frames[-1]["move"])
    actual_attackers=[]
    private_fatal=[]
    surviving=[]
    for alternative in referee.fow_moves(board):
        certificate=certified_attackers(view,alternative)
        board.push(alternative)
        hits=set(board.attackers(not white,board.king(white)))
        assert set(certificate)<=hits, (game["id"],alternative)
        if certificate:
            private_fatal.append(alternative.uci())
        if not hits:
            surviving.append(alternative.uci())
        if alternative==last:
            actual_attackers=sorted(hits)
        board.pop()
    assert actual_attackers and last.uci() not in surviving
    count=(len(frames)-1+int(white))//2
    assert len(rows) in (count-1,count)
    final=rows[-1] if len(rows)==count else {}
    if final:
        assert final["move"]==last.uci() and final["decision"]==count
    return dict(id=game["id"],side=side,opponent=spec["opponent"],turn=count,move=last.uci(),
                visibleAttackers=[chess.square_name(s) for s in actual_attackers if view[s] not in '?-'],
                actualAttackers=[chess.square_name(s) for s in actual_attackers],
                certifiedAttackers=[chess.square_name(s) for s in certified_attackers(view,last)],
                certifiedFatalMoves=private_fatal,survivingMovesOnRefereeBoard=surviving,
                finalSource=final.get("decisionSource"),bank=frames[-2]["clocks"][int(not white)],
                finalBeliefSeconds=final.get("beliefSeconds"),positions=final.get("positions"),
                policy=final.get("strategy"),privateView=view,
                replaySha256=hashlib.sha256((folder/"replay.json.gz").read_bytes()).hexdigest())


def main():
    roster=[s for s in load(FIELD/"match-roster.json") if s["arm"]=="ordinary"]
    assert len(roster)==len({s["id"] for s in roster})==144
    losses=[]
    clock=Counter()
    for s in roster:
        folder=FIELD/"match"/s["id"]
        score=load(folder/"score.json")
        assert score["id"]==s["id"] and score["forfeit"] is None
        with gzip.open(folder/"replay.json.gz","rt") as f:
            game=json.load(f)
        assert game["id"]==s["id"] and game["timeControl"]==dict(baseSeconds=180,incrementSeconds=2)
        with gzip.open(folder/(s["color"]+".jsonl.gz"),"rt") as f:
            rows=[json.loads(line) for line in f]
        spent=[r.get("beliefSeconds",0) for r in rows if "beliefSeconds" in r]
        instrumented=any(t>5 for t in spent)
        outcome={0:"loss",.5:"draw",1:"win"}[score["points"]]
        clock[outcome]+=1
        clock[outcome+"WithMeasuredBeliefOver5"]+=int(instrumented)
        if outcome=="loss":
            losses.append(loser_case(folder,game,rows,s))
    return dict(scope="All 144 ordinary-arm games in the completed 432-game Linux field. Retrospective loss characterization. Referee truth audits terminal exposure only. Unknown squares block a private line certificate. Surviving one opposing reply does not imply a win.",
                denominator=dict(clock),losses=losses,summary=dict(
                    cases=len(losses),completedFinalSearch=sum(r["finalSource"]=="search" for r in losses),
                    sourceCounts=dict(Counter(str(r["finalSource"]) for r in losses)),
                    finalBankMedian=median(r["bank"] for r in losses),
                    certifiedByView=sum(bool(r["certifiedAttackers"]) for r in losses),
                    attackerVisible=sum(bool(r["visibleAttackers"]) for r in losses),
                    withSurvivingAlternative=sum(bool(r["survivingMovesOnRefereeBoard"]) for r in losses),
                    ordinaryWithSurvivingAlternative=sum(r["finalSource"]=="search" and bool(r["survivingMovesOnRefereeBoard"]) for r in losses),
                    beliefOver5OnTerminalTurn=sum((r["finalBeliefSeconds"] or 0)>5 for r in losses)))


if __name__=="__main__":
    result=main()
    path=FIELD/"ordinary-final-belief-and-private-danger.json"
    if path.exists():
        assert load(path)==result
    else:
        with path.open("x") as stream:
            json.dump(result,stream,indent=2)
    print(json.dumps(result["summary"]))
