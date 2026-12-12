"""Qualify private feature transport without using historical outcome labels, then lock fresh slots."""
import hashlib
import json
from pathlib import Path
import random
import statistics
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_paired_preference import model,study

ID="sketch5-v6-paired-preference-2026-11-21-v1"
HERE=Path(__file__).resolve().parent
SOURCE=ROOT/"results/sketch5-v6-forced-pairs-2026-11-20-v1"
LOCAL=ROOT/"results/local-v6-paired-preference-preflight-2026-11-21-v1.json"

def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path,data):
    with path.open("x") as f:
        json.dump(data,f,indent=2,sort_keys=True)
        f.write("\n")

def qualify():
    files=sorted((SOURCE/"pilot").glob("*/decision.json"),key=lambda p:hashlib.sha256(str(p.relative_to(ROOT)).encode()).digest())
    checked=[];elapsed=[];xs=[]
    for file in files[:16]:
        d=study.read(file)
        t=time.monotonic()
        x=model.features(d)
        elapsed.append(time.monotonic()-t)
        d["weightedSearchRoots"].reverse()
        x2=model.features(d)
        assert len(x)==len(model.NAMES) and max(abs(a-b) for a,b in zip(x,x2))<1e-9
        checked.append([str(file.relative_to(ROOT)),hashfile(file)])
        xs.append(x)
    assert len(xs)==16 and len({tuple(round(v,5) for v in x) for x in xs})>=12
    n=len(model.NAMES)
    fixture=[([v]+[0.]*(n-1),.25*v,1.) for v in (-2,-1,0,1,2)]
    weights=model.fit(fixture)
    assert model.predict(weights,fixture[0][0])<-.3 and model.predict(weights,fixture[-1][0])>.3
    assert max(abs(v) for v in weights["coef"][1:])<1e-12
    return dict(decisions=checked,realOutcomeFilesRead=0,features=model.NAMES,latencyMedian=statistics.median(elapsed),
                latencyMax=max(elapsed),rootOrderParity=True,syntheticFit=True)

def prepare():
    plan=study.read(ROOT/"benchmarks/plans/sketch5-v6-forced-pairs-2026-11-20-v1.json")
    for path,sha in plan["hashes"].items():
        assert hashfile(ROOT/path)==sha,path
    plan.pop("excludedOpenings")
    plan["id"]=ID;plan["output"]="results/"+ID
    plan["design"]=str((HERE/"design.md").relative_to(ROOT))
    plan["bootstrapSeed"]=2141836201
    plan["resources"]["maximumWorkers"]=64
    for name in ("study.py","model.py","prepare.py","design.md"):
        p=HERE/name;plan["hashes"][str(p.relative_to(ROOT))]=hashfile(p)
    phase_names=("opening","middle","late")
    specs=[]
    for i in range(204):
        qualification=i<4
        identical=4<=i<12
        stage="qualification" if qualification else "control" if identical else "pilot"
        j=i-(0 if qualification else 4 if identical else 12)
        side=j%2
        phase=j//2%3
        ply=4+side if qualification else (10,24,40)[phase]+side
        pairs=2 if qualification or identical else 4
        specs.append(dict(id=f"{stage}-{j:03}",stage=stage,side=side,phase="fixture" if qualification else phase_names[phase],
                          firstPly=ply,lastPly=ply if qualification else ply+5,opponent="candidate",
                          prefixSeeds=[2044117001+i],futureSeeds=[2054404001+i*32+k*4 for k in range(pairs)]))
    plan["qualification"]=specs[:4]
    plan["slots"]=specs[4:]
    random.Random(2054404001).shuffle(plan["slots"])
    streams=[s for p in specs for s in p["prefixSeeds"]+p["futureSeeds"]]
    assert len(streams)==len(set(streams))
    plan["localFeatureQualification"]=hashfile(LOCAL)
    plan["gates"]=dict(minTrainingOpenings=40,minEvaluationOpenings=20,minIdenticalOrigins=6,
                       minSwitchOpenings=8,minMeanPointsGain=.04,positiveLowerBound=.95)
    write(ROOT/"benchmarks/plans"/(ID+".json"),plan)

if __name__=="__main__":
    with compute_slot("Qualify paired latent-board features and freeze fresh Linux cohorts"):
        write(LOCAL,qualify())
        prepare()

