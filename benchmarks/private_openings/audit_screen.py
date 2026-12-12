"""Independently reconstruct game scores, private opening moves and last decisions."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-private-openings-2026-11-14-v1"


def main():
    folder=ROOT/"results"/ID
    plan=read(ROOT/"benchmarks/plans"/(ID+".json"))
    assert read(folder/"protocol.json")==plan
    assert sha(ROOT/plan["archive"])==plan["archiveSha256"]==sha(ROOT/"dist/fogitos-selected-2026-11-13.zip")
    table=read(ROOT/plan["book"])
    assert sha(ROOT/plan["book"])==plan["hashes"][plan["book"]]
    games=[]
    totals=defaultdict(Counter)
    for spec in plan["games"]:
        d=folder/spec["id"]/"game"
        s=read(d/"summary.json")
        replay=read(d/"replay.json")
        audit=read(d/"audit.json")
        side=spec["color"]
        color=side=="white"
        rows={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
        board=FowBoard()
        reps=Counter({position_key(board):1})
        views=[]
        own=[]
        book=[]
        frames=replay["frames"]
        for ply,f in enumerate(frames):
            assert f["ply"]==ply and f[side]==observation(board,color)
            assert all(math.isfinite(t) and t>0 for t in f["clocks"])
            views.append(f[side])
            if ply==len(frames)-1:
                break
            move=chess.Move.from_uci(frames[ply+1]["move"])
            assert move in fow_moves(board) and outcome(board,reps) is None
            if board.turn==color:
                r=rows[ply]
                assert r["move"]==move.uci() and r["error"] is None
                if r.get("policyAction")=="private-opening:pre":
                    import hashlib
                    key=hashlib.sha256("|".join([side,*views,*own]).encode("ascii")).hexdigest()
                    assert ply<8 and table[key]["move"]==r["move"] and r["source"]=="book"
                    book.append([ply,r["move"]])
                own.append(r["move"])
            board.push(move)
            reps[position_key(board)]+=1
        result,reason=outcome(board,reps)
        points=.5 if result=="1/2-1/2" else float((result=="1-0")==color)
        assert (replay["id"],result,reason,points)==(spec["id"],s["result"],s["reason"],s["score"])
        assert s["failure"] is None and not replay.get("failedSide") and audit["opening"]["committed"]==len(book)
        src=Counter(r["source"] for r in rows.values())
        t=totals[spec["stage"],spec["opponent"],side]
        t.update(dict(games=1,points=points,bookDecisions=len(book),extendedBook=sum(p>=2 for p,_ in book),
                      emergency=src["emergency"],decisions=len(rows)))
        t["W" if points==1 else "D" if points==.5 else "L"]+=1
        last=rows[max(rows)]
        enemy=board.king(color)
        attackers=[chess.square_name(i) for i in board.attackers(not color,enemy)]
        games.append(dict(id=spec["id"],stage=spec["stage"],side=side,opponent=spec["opponent"],seed=spec["seed"],
            points=points,reason=reason,plies=len(frames)-1,book=book, sources=src,finalChoice=last["move"],
            finalSource=last["source"], finalOwnKing=chess.square_name(enemy), finalKingAttackers=attackers,
            visibleThen={s:frames[last["ply"]][side][chess.parse_square(s)] for s in attackers},
            finalRoots=len(last["roots"]), minimumCandidateClock=min(f["clocks"][0 if color else 1] for f in frames),
            replaySha=sha(d/"replay.json"),traceSha=sha(d/"candidate.jsonl"),serverAuditSha=sha(d/"audit.json")))
    gate=read(folder/"gate.json")
    review={}
    for opp in ("release","auxiliary"):
        scored=[g for g in games if g["stage"]=="population" and g["opponent"]==opp]
        pairs=defaultdict(list)
        for g in scored:
            pairs[g["seed"]].append(g["points"])
        assert len(pairs)==12 and all(len(x)==2 for x in pairs.values())
        paired=[sum(x) for x in pairs.values()]
        rng=random.Random(1765)
        distribution=sorted(sum(rng.choices(paired,k=12))/24 for _ in range(5000))
        review[opp]=dict(points=sum(paired),games=len(scored),pairedScoreInterval=[distribution[124],distribution[4874]],
                         medianPlies=median(g["plies"] for g in scored))
        assert sum(paired)==gate["totals"][opp]["points"] and len(scored)==24
    assert gate["passed"]==all(r["points"]>=15 for r in review.values()) and len(games)==56
    result=dict(games=games,bySeat={" ".join(k):v for k,v in totals.items()},screen=review,passed=gate["passed"],
                archiveSha=plan["archiveSha256"],bookSha=sha(ROOT/plan["book"]),protocolSha=sha(folder/"protocol.json"))
    save(ROOT/"results/private-opening-screen-audit-2026-11-14.json",result)
    print(review,dict(totals))


if __name__=="__main__":
    with compute_slot("replay all archived private opening games"):
        main()
