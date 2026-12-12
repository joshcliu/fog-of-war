"""Group zero-current-board decisions into episodes in the v5 observation cohort."""
from collections import Counter
from itertools import groupby
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def material(board, color):
    white=sum((board.count(c)-board.count(c.lower()))*value for c,value in zip("PNBRQ",(1,3,3,5,9),strict=True))
    return white if color=="white" else -white


def run():
    design=read(Path(__file__).resolve().with_name("residual_clock.json"))
    root=ROOT/"results"/design["id"]
    protocol=read(root/"protocol.json")
    assert read(root/"review.json")["failures"]==0
    episodes=[]
    scores={"everEmpty":[],"alwaysCurrent":[]}
    counts=Counter()
    for g in protocol["games"]:
        if g["stage"]!="population":continue
        folder=root/g["arm"]/g["id"]/"game"
        with (folder/"candidate.jsonl").open() as f:
            rows=list(map(json.loads,f))
        score=read(folder/"summary.json")["score"]
        empty=any(r["currentWorlds"]==0 for r in rows)
        scores["everEmpty" if empty else "alwaysCurrent"].append(score)
        counts["decisions"]+=len(rows)
        if not empty:continue
        frames=read(folder/"replay.json")["frames"]
        for is_empty,group in groupby(range(len(rows)),key=lambda i:rows[i]["currentWorlds"]==0):
            seq=list(group)
            if not is_empty:continue
            i,j=seq[0],seq[-1]
            start,end=rows[i],rows[j]
            assert all(rows[k]["source"]=="emergency" for k in seq)
            counts["unfinishedEmpty"]+=sum(not rows[k]["enumerationComplete"] for k in seq)
            counts["completedEmpty"]+=sum(bool(rows[k]["enumerationComplete"]) for k in seq)
            episodes.append(dict(game=g["id"],color=g["color"],start=start["ply"],end=end["ply"],turns=len(seq),
                 recovered=j+1<len(rows),previousWorlds=rows[i-1]["currentWorlds"] if i else None,
                 latestClock=start["inputClockSeconds"],score=score,
                 materialBefore=material(frames[start["ply"]]["board"],g["color"]),
                 materialAtLastEmpty=material(frames[end["ply"]]["board"],g["color"])))
    result=dict(stats=dict(counts),episodes=episodes,regained=sum(e["recovered"] for e in episodes),
         perGroup={name:dict(games=len(vals),points=sum(vals)) for name,vals in scores.items()},
         sourceStudy=sha(root/"review.json"))
    out=ROOT/"results/local-residual-root-support-2026-11-17-v1/depletions.json"
    save(out,result)
    print(result["stats"],result["perGroup"])


if __name__=="__main__":
    with compute_slot("inspect all v5 belief depletions in the residual-clock cohort"):
        run()
