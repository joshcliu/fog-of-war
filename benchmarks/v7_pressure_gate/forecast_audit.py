"""Measure the live difference between forecasting a big pool and forecasting an actual bad reply."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import mean
import sys

def turns(path):
    with gzip.open(path,"rt") as f:return [json.loads(l) for l in f]
def audit(base,output):
    totals=defaultdict(list)
    for f in sorted((base/"match").glob("*/audited.json")):
        row=json.loads(f.read_bytes())
        if row["arm"]!="challenger" or row["opponent"] not in ("v6","v7"): continue
        side=row["color"]; other="black" if side=="white" else "white"
        own=turns(f.parent/(side+".jsonl.gz")); opposing=turns(f.parent/(other+".jsonl.gz"))
        for i,t in enumerate(own):
            j=i-int(side=="white")
            if i<2 or j<0 or j+1>=len(opposing) or "opponentLargePoolProbability" not in t:continue
            next_action=opposing[j+1]
            outcomes={"turns":1,"switch":int(t.get("mobilitySwitch",False)),
                      "fallbackOnReply":int(next_action["decisionSource"]!="search"),
                      "fallbackWithinThreeReplies":int(any(z["decisionSource"]!="search" for z in opposing[j+1:j+4]))}
            last=opposing[j]
            if "approximateBelief" in last and "positions" in last:
                outcomes["largeExactPrevious"]=int(not last["approximateBelief"] and last["positions"]>=100000)
            if "beliefSeconds" in next_action:outcomes["secondsNextUpdate"]=next_action["beliefSeconds"]
            totals[(row["opponent"],t["pressureForecastActive"])].append(outcomes)
    answer={}
    for (opponent,flag),records in sorted(totals.items()):
        data={}
        for k in sorted(set().union(*(r.keys() for r in records))):
            values=[r[k] for r in records if k in r]
            data[k]=dict(sum=sum(values),mean=mean(values),count=len(values))
        answer[f"{opponent}-{'flagged' if flag else 'other'}"]=data
    output.write_text(json.dumps(answer,indent=2)+"\n")
if __name__=="__main__":audit(Path(sys.argv[1]),Path(sys.argv[2]))
