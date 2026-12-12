"""Audit when an unseen attacker reached its square before an avoidable king exposure."""
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model import last_seen_attackers as earlier
from benchmarks.v7_compiled_view.terminal_audit import referee
import chess


def facts(frames,side,ply,uci):
    white=side=="white"
    board=referee.FowBoard()
    for f in frames[1:ply+1]:
        board.push_uci(f["move"])
    assert board.turn==white and referee.observation(board,white)==frames[ply][side]
    move=board.parse_uci(uci)
    assert move in referee.fow_moves(board)
    pre=board.is_attacked_by(not white,board.king(white))
    kingstep=move.from_square==board.king(white)
    board.push(move)
    targets=list(board.attackers(not white,board.king(white)))
    board.pop()
    assert targets
    pieces=[]
    for square in targets:
        unit=board.piece_at(square).symbol()
        start=ply
        while start and frames[start-1]["board"][square]==unit:
            start-=1
        # The opposing piece continuously occupied the square on every referee ply.
        # A same-color piece cannot replace a friendly piece with a move.
        later_replies=sum((i%2==0)==white for i in range(start+1,ply+1))
        pieces.append(dict(square=chess.square_name(square),piece=unit,arrivedAtPly=start,
                           opponentMovesSince=later_replies,visible=frames[ply][side][square]!='?'))
    return dict(attackers=pieces,alreadyAttacked=pre,movedKing=kingstep,
                newestArrival=min(p["opponentMovesSince"] for p in pieces),
                visionChanged=ply>0 and frames[ply-1][side]!=frames[ply][side])


def summarize(rows):
    ages=[r["newestArrival"] for r in rows]
    return dict(decisions=len(rows),immediatelyPrevious=sum(a==0 for a in ages),
                oneOrTwoEarlier=sum(a in (1,2) for a in ages),atLeastThreeEarlier=sum(a>=3 for a in ages),
                medianOpposingMovesSince=median(ages),alreadyAttacked=sum(r["alreadyAttacked"] for r in rows),
                lastReplyChangedVision=sum(r["visionChanged"] for r in rows),
                lastReplyInvisibleAndAttackerJustArrived=sum(not r["visionChanged"] and r["newestArrival"]==0 for r in rows))


def main():
    panels={}
    for name in ("Greek","Top-30"):
        source=json.loads((earlier.PANEL/(name+"-games.json")).read_bytes())
        for loser in ("native","hist"):
            rows=[]
            sign=1 if loser=="native" else -1
            for g in source["games"]:
                e=g["panel"]["search"]
                if e["difference"]!=sign:
                    continue
                raw=(earlier.ARCHIVE/(g["id"]+".json")).read_bytes()
                assert earlier.sha256(raw).hexdigest()==g["replay"]
                f=json.loads(raw)["frames"]
                rows.append(dict(game=g["id"],side=g["side"],ply=e["ply"],move=e[loser],**facts(f,g["side"],e["ply"],e[loser])))
            panels[name+"-"+loser]=dict(summary=summarize(rows),rows=rows)
    target=earlier.PANEL/"attacker-arrival-audit.json"
    if target.exists():
        assert json.loads(target.read_bytes())==panels
    else:
        with target.open("x") as stream:
            json.dump(panels,stream,indent=2)
    print(json.dumps({k:v["summary"] for k,v in panels.items()}))


if __name__=="__main__":
    main()
