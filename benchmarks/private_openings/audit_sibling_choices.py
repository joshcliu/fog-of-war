"""Forensic coverage on the nine preselected pairs with a shared escape."""
from collections import Counter
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save


def main():
    pairs=read(ROOT/"results/local-private-sibling-positions-2026-11-14-v1/pairs.json")
    output=[]
    for pair in pairs:
        if not pair["survivalFlip"] or not pair["commonSurviving"]:
            continue
        folder=ROOT/"results/sketch5-private-openings-2026-11-14-v1"/pair["game"]/"game"
        replay=read(folder/"replay.json")
        ply=pair["ply"]
        row=next(r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()) if r["ply"]==ply)
        side=ply%2==0
        assert row["move"]==pair["own"]
        risk={}
        actions=[row["move"],*pair["commonSurviving"]]
        for a in actions:
            hits=n=0
            for fen in row["roots"]:
                board=FowBoard(fen)
                assert board.turn==side and observation(board,side)==replay["frames"][ply]["white" if side else "black"]
                move=chess.Move.from_uci(a)
                if move not in fow_moves(board):
                    continue
                n+=1
                board.push(move)
                hits+=board.is_attacked_by(not side,board.king(side))
            risk[a]=[hits,n]
        guard=row.get("kingGuard") or {}
        complete=guard.get("completed",False) and guard["digest"]==row["digest"] and guard["endpoint"]==row["endpoint"]
        logged={a:guard["counts"].get(a,[]) for a in actions} if complete else {}
        output.append(dict(game=pair["game"],ply=ply,own=pair["own"],actualLostImmediately=pair["ownScores"][0]==0,
                    source=row["source"],n=len(row["roots"]),commonEscapes=pair["commonSurviving"],rootRisks=risk,
                    guardRisks=logged,values={a:guard.get("values",{}).get(a) for a in actions} if complete else {}))
    summary=Counter()
    for r in output:
        tag="lossOnActual" if r["actualLostImmediately"] else "lossOnAlternative"
        summary[tag]+=1
        if not r["n"]:
            summary["emptyRoots"]+=1
        elif r["rootRisks"][r["own"]][0]==0:
            summary["rootsMissChosenDanger"]+=1
        else:
            summary["rootsRepresentChosenDanger"]+=1
        gu=r["guardRisks"]
        if gu and gu[r["own"]] and gu[r["own"]][1]>0:
            summary["largerScanFlagsOwn"]+=1
            if any(gu[a] and gu[a][0]==gu[r["own"]][0] and gu[a][1]<gu[r["own"]][1] for a in r["commonEscapes"]):
                summary["largerScanShowsLowerRiskSharedEscape"]+=1
    save(ROOT/"results/private-sibling-choice-audit-2026-11-14.json",dict(summary=summary,rows=output))
    print(dict(summary))


if __name__=="__main__":
    with compute_slot("audit observed root risks for shared escapes"):
        main()
