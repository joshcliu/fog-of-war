"""Fit conservative frozen-update latency rates to paired native replay measurements."""
import hashlib
import json
from pathlib import Path
from statistics import median

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"results/sketch5-v7-exact-belief-engine-2026-11-23-v1"


def calibrate():
    records=[]
    pins={}
    for i,case in enumerate(json.loads((SOURCE/"protocol.json").read_bytes())["cases"]):
        folder=SOURCE/str(i)
        seed=Path(case["folder"]).name.split("-")[1]
        split=int(hashlib.sha256(seed.encode()).hexdigest(),16)%2
        trials={}
        for mode in ("frozen","combined"):
            copies=[]
            for file in sorted(folder.glob(f"*-{mode}.txt")):
                pins[str(file.relative_to(ROOT))]=hashlib.sha256(file.read_bytes()).hexdigest()
                copies.append([line.split() for line in file.read_text().splitlines()])
            assert len(copies)==2
            trials[mode]=copies
        runs=trials["frozen"]+trials["combined"]
        assert all([r[2:] for r in t]==[r[2:] for r in runs[0]] for t in runs)
        for j,row in enumerate(runs[0]):
            generated=int(row[-1])
            if row[3]!="1" or generated<1_000_000:
                continue
            dense=row[-2]!=runs[0][j-1][-2] or int(row[5])*10>=generated
            slow,fast=(median(float(t[j][0]) for t in trials[m]) for m in ("frozen","combined"))
            records.append(dict(case=i,step=j,split=split,dense=dense,generated=generated,slow=slow,fast=fast))
    # Round down the lowest reference cost observed on calibration openings in each bucket.
    rates=[int(min(r["slow"]/r["generated"]*1e9 for r in records if r["split"]==0 and r["dense"]==d))
           for d in (False,True)]
    hold=[r for r in records if r["split"]==1]
    for r in hold:
        estimate=rates[int(r["dense"])]*r["generated"]*1e-9-r["fast"]
        r["credit"]=max(0.,min(estimate,.25*r["fast"])) if r["fast"]>=.25 else 0.
    observed=sum(r["slow"]-r["fast"] for r in hold)
    credited=sum(r["credit"] for r in hold)
    assert 0<credited<=observed and all(r["credit"]<=max(0.,r["slow"]-r["fast"])+.001 for r in hold)
    return dict(ratesNs=rates,heldOutEvents=len(hold),observedSecondsSaved=observed,
                estimatedCreditSeconds=credited,events=records,sourceHashes=pins)


if __name__=="__main__":
    print(json.dumps(calibrate(),indent=2))
