"""Locate material changes in the actual score trajectory for the finished private-search tournament."""
from pathlib import Path
from collections import defaultdict
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import material
from benchmarks.placement_ratio.study import facts
from benchmarks.submission_composition.study import read,save,sha


def run(folder):
    source=folder/"independent-review.json"
    verified=read(source)
    assert verified["failures"]==0 and verified["games"]==152
    cases=[]
    cells=defaultdict(list)
    for r in verified["decisions"]:
        side=r["id"].rsplit("-",1)[1]
        replay=read(ROOT/r["path"]/"replay.json")
        trajectory=[material(b,side=="white") for _,b in facts(replay)]
        end=r["last"]["ply"]
        assert trajectory[end]==r["last"]["materialLead"]
        balances={str(offset):trajectory[end-offset] if end>=offset else None for offset in (0,8,16,32)}
        trough=min(trajectory[:end+1])
        drop_from_peak=max(trajectory[:end+1])-trajectory[end]
        case=dict(id=r["id"],outcome=r["outcome"],ply=end,balance=balances,trough=trough,dropFromPeak=drop_from_peak)
        cells[f'{r["arm"]}/{r["opponent"]}/{r["outcome"]}'].append(case)
        cases.append(case)
    result={}
    for k,matches in cells.items():
        agg={}
        for delay in (0,8,16,32):
            values=[r["balance"][str(delay)] for r in matches if r["balance"][str(delay)] is not None]
            agg[str(delay)]=dict(games=len(values),ahead=sum(v>0 for v in values),even=values.count(0),
                                 behind=sum(v<0 for v in values),median=median(values) if values else None)
        result[k]=agg
    save(folder/"closed-material-trajectories.json",dict(cells=result,cases=cases,source=sha(source),
                note="True-board conventional material 1/3/3/5/9, excluding kings. Offsets are plies before the candidate's final decision, restricted to games long enough to reach them."))
    print(result["support/frozen/0.0"])

if __name__=="__main__":
    with compute_slot("independent postgame material trajectory review"):
        run(Path(sys.argv[1]))
