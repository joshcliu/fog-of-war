"""Describe the material balance before archived games ended, independently of the draw."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.forecast import CAPTURE_ID
from benchmarks.submission_composition.study import read,save,sha


def run():
    plan=read(ROOT/"results"/CAPTURE_ID/"protocol.json")
    rows=[]
    weights={"q":9,"r":5,"b":3,"n":3,"p":1}
    for case in plan["cases"]:
        g=ROOT/case["game"]
        f=read(g/"replay.json")["frames"]
        sign=1 if case["color"]=="white" else -1
        margin=[sign*sum((1 if p.isupper() else -1)*weights.get(p.lower(),0) for p in v["board"]) for v in f]
        rows.append(dict(game=case["game"],score=read(g/"summary.json")["score"],material={
            str(lag):margin[-2-lag] if len(margin)>=lag+2 else None for lag in (0,8,16,32)}))
    summary=defaultdict(dict)
    for pts in (0.,.5,1.):
        for lag in (0,8,16,32):
            vals=[x["material"][str(lag)] for x in rows if x["score"]==pts and x["material"][str(lag)] is not None]
            summary[str(pts)][str(lag)]=dict(count=len(vals),median=median(vals),behindThree=sum(v<=-3 for v in vals))
    result=dict(summary=dict(summary),rows=rows,code=sha(Path(__file__)))
    out=ROOT/"results/local-full-belief-material-trajectory-2026-11-18-v1.json"
    if out.exists():assert read(out)==result
    else:save(out,result)
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("score material before terminal moves on every audited game"):run()
