"""Independently audit raw native output and relate target times to the historical bank."""
from hashlib import sha256
from pathlib import Path
import gzip
import json
import math
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[2]
MODES=("frozen","compiled","batch","collector","combined")


def audit(folder):
    plan=json.loads((folder/"protocol.json").read_bytes())
    arms={mode:[] for mode in MODES}
    transactions=0
    for idx,c in enumerate(plan["cases"]):
        game=ROOT/c["folder"]
        with gzip.open(game/(c["side"]+".jsonl.gz"),"rt") as trace:
            recorded=list(map(json.loads,trace))[c["turn"]-1]
        if recorded["decision"]!=c["turn"] or recorded["positions"]!=c["positions"]:raise ValueError("Bad public audit key")
        limit=recorded["bank"]-min(2.,recorded["bank"]*.25)
        first=None
        for trial,mode in enumerate(c["order"]):
            rows=[line.split() for line in (folder/str(idx)/f"{trial}-{mode}.txt").read_text().splitlines()]
            state=tuple(tuple(r[2:]) for r in rows)
            if first is None:first=state
            if first!=state:raise ValueError(f"Ordered digest/count mismatch at case {idx} trial {trial}")
            if len(rows)<3 or [int(r[2]) for r in rows[-3:]]!=[1,0,0]:
                raise ValueError("Own move and final two observations out of sequence")
            transactions+=len(rows)
            target=sum(float(r[0]) for r in rows[-2:])
            cost=target+float(rows[-3][0])
            arms[mode].append(dict(case=idx,group=c["group"],target=target,prefix=sum(float(r[0]) for r in rows),
                exceedsHistoricalHardBank=cost>=limit,
                rssMiB=max(int(r[1]) for r in rows)/1024))
    summary={}
    for mode,rows in arms.items():
        slow=[r for r in rows if r["group"]!="ordinary"]
        times=[r["target"] for r in slow]
        summary[mode]=dict(pooledSlow=sum(times)/2,pooledOrdinary=sum(r["prefix"] for r in rows if r["group"]=="ordinary")/2,
            maxTarget=max(times),over10=sum(t>10 for t in times),tailMeasurements=len(times),
            actualClockCrossings=sum(r["exceedsHistoricalHardBank"] for r in rows),maxPeakMiB=max(r["rssMiB"] for r in rows))
    return dict(replayExecutions=sum(map(len,arms.values())),nativeTransactions=transactions,
        cases=len(plan["cases"]),arms=summary,
        scope="All pins at enrollment. Historical clock crossing compares replayed own move and both observations to the original turn bank less the supervisor safety margin. It excludes search, controller and scheduling overhead.")
if __name__=="__main__":
    folder=ROOT/"results/sketch5-v7-exact-belief-engine-2026-11-23-v1"
    result=audit(folder)
    print(json.dumps(result,indent=2))
