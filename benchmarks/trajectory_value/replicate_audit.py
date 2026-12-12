"""Measure how reproducibly paired returns order two moves, using the fixed corpus split."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.trajectory_value.data import catalog,read
from benchmarks.leaf_learning.fit import write


def run():
    plan=read(Path(__file__).with_name("protocol.json"))
    out=ROOT/plan["output"]
    fit=read(out/"corpus.json")
    allowed={p["key"] for p in fit["panels"] if p["reason"]=="included"}
    scores=defaultdict(list)
    for r in catalog(plan):
        c=r["case"]
        if r["name"]+"/"+c["id"] not in allowed:continue
        cells=defaultdict(dict)
        for j in r["jobs"]:
            row=read(r["folder"]/f"branch-{j['index']:04d}"/"result.json")
            assert row["job"]==j
            points={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[row["result"]]
            cells[j["opponent"],j["repeat"]][j["action"]]=points
        for op in sorted({d for d,k in cells}):
            repeat=sorted([x for d,x in cells if op==d])
            for first,second in zip(repeat[::2],repeat[1::2]):
                for a,b in combinations(range(len(c["actions"])),2):
                    d0=cells[op,first][a]-cells[op,first][b]
                    d1=cells[op,second][a]-cells[op,second][b]
                    scores[r["split"]].append((r["group"],op,d0,d1))
    report={}
    for s,rows in scores.items():
        data=np.array([[a,b] for _,_,a,b in rows])
        nonzero=(data!=0).all(axis=1)
        same=nonzero&(data.prod(axis=1)>0)
        group=defaultdict(list)
        for g,_,a,b in rows:
            # Held-out improvement of picking the winner of the other repeat versus a uniform tie.
            group[g].append((np.sign(a)*b+np.sign(b)*a)/4)
        values=np.array([np.mean(v) for v in group.values()])
        rng=np.random.default_rng(11627)
        interval=np.quantile(values[rng.integers(len(values),size=(10000,len(values)))].mean(axis=1),[.025,.975])
        report[s]=dict(pairedRepeatCells=len(rows),twoStrictComparisons=int(nonzero.sum()),
                       strictOrdersAgree=int(same.sum()),strictOrdersReverse=int(nonzero.sum()-same.sum()),
                       atLeastOneTie=int((~nonzero).sum()),openingGroups=len(group),
                       oppositeRepeatPickGainOverEvenMix=float(values.mean()),grouped95=interval.tolist())
    dest=out/"repeat-reliability.json"
    if dest.exists():assert read(dest)==report
    else:write(dest,report)
    print(report)


if __name__=="__main__":
    with compute_slot("repeat reliability of controlled king-capture returns"):
        run()
