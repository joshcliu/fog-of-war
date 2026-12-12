"""Count decisions with alternatives better on both saved private indicators."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.submission_composition.study import read,save,sha


def alternatives(row):
    scan=row.get("kingGuard") or {}
    played=row["move"]
    if not scan.get("completed") or scan["endpoint"]!=row["endpoint"] or scan["digest"]!=row["digest"]:
        return None
    scores=scan["values"]
    exposures={k:n for k,(support,n) in scan["counts"].items() if support==scan["worlds"] and k in scores}
    if played not in exposures:
        return None
    better=[k for k in exposures if exposures[k]<exposures[played] and scores[k]>scores[played]]
    ordered=sorted(better,key=lambda k:(exposures[k],-scores[k],k))
    return dict(worlds=scan["worlds"],playedValue=scores[played],playedExposures=exposures[played],
                zeroExposure=any(n==0 for n in exposures.values()),alternatives=len(ordered),
                first=dict(move=ordered[0],value=scores[ordered[0]],exposures=exposures[ordered[0]]) if ordered else None)


def main():
    root=ROOT/"results/sketch5-fast-material-games-2026-11-18-v1"
    protocol=read(root/"protocol.json")
    groups=defaultdict(Counter)
    decisions=[]
    pins={}
    for g in protocol["games"]:
        if g["stage"]!="population":
            continue
        folder=root/"memory"/g["id"]/"game"
        assert read(folder/"audit.json")["passed"]
        frames=read(folder/"replay.json")["frames"]
        board=FowBoard()
        for name in ("replay.json","candidate.jsonl"):
            pins[str((folder/name).relative_to(ROOT))]=sha(folder/name)
        rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        group=groups[g["opponent"]]
        group["games"]+=1
        for ply in range(len(frames)-1):
            move=chess.Move.from_uci(frames[ply+1]["move"])
            if ply in rows:
                row=rows[ply]
                assert row["move"]==move.uci() and frames[ply][g["color"]]==observation(board,board.turn)
                group["turns"]+=1
                selected=alternatives(row)
                if selected:
                    group["completedScans"]+=1
                    actual=danger(board,move,board.turn)
                    group["actualFatalInScans"]+=actual
                    group["actualFatalWithZeroExposureAlternative"]+=int(actual and selected["zeroExposure"])
                    if selected["first"]:
                        alt=chess.Move.from_uci(selected["first"]["move"])
                        assert alt in fow_moves(board)
                        other=danger(board,alt,board.turn)
                        saved=row["anytimeSearch"]["usedCheckedCheckpoint"]
                        group.update(dict(strictlyDominated=1,savedAmongDominated=int(saved),averted=int(actual and not other),
                                          introduced=int(other and not actual),bothFatal=int(actual and other)))
                        decisions.append(dict(game=g["id"],ply=ply,played=row["move"],**selected,
                                              usedSavedMove=saved,actualExposure=actual,alternativeExposure=other))
            board.push(move)
    assert all(g["games"]==24 for g in groups.values())
    return dict(groups=groups,decisions=decisions,inputs=pins,scope="Retrospective one-turn descriptive audit. Strictly better logged action value and fewer exposures in the same complete independent scan. Select the lowest risk, then highest value, then UCI before referee grading. No estimate of eventual points or other turns after intervening.")


if __name__=="__main__":
    with compute_slot("Archived published-move tradeoffs"):
        result=main()
        save(ROOT/"results/local-rc4-published-tradeoffs-2026-11-18-v1.json",result)
        print(result["groups"])
