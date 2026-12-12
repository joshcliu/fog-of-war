"""Prospective paired-return learning on natural prefixes with disjoint opening clusters."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import hashlib
import json
import random
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_forced_pairs import build,family
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_paired_preference import model

def read(path):
    return json.loads(path.read_bytes())

def fold(opening):
    return int(hashlib.sha256(("v6-private-choice-1/"+opening).encode()).hexdigest(),16)%3

def one(p,spec,dest):
    fixed=spec["stage"]=="qualification"
    seed=spec["prefixSeeds"][0]
    with ExitStack() as scope:
        seats=family.seats_for(p,spec,seed,scope,fixed)
        selected,record=family.choose_origin(p,spec,seed,seats,fixed)
        shared.save(dest/"enrollment.json",record)
        if selected is None:
            return dict(ok=not fixed,enrolled=False,spec=spec,record=record)
        g,row=selected
        live.log_game(dest,"prefix",g,{"result":"*","reason":"enrolled private decision"})
        roots=family.lab(seats[spec["side"]].workers[0],"LABROOTS")["roots"]
        assert len(roots)==row["rootWorlds"] and all(w>=0 for _,w in roots)
        decision=dict(row=row,clocks=g.clocks,ply=len(g.trace),privateWire=g.wire_input[spec["side"]],
                      weightedSearchRoots=roots,ownMoves=[item["move"] for item in g.trace[spec["side"]::2]])
        shared.save(dest/"decision.json",decision)
        started=time.monotonic()
        x=model.features(decision)
        shared.save(dest/"features.json",dict(x=x,seconds=time.monotonic()-started))
        pairs=family.experiment(spec,p,seats,g,row,dest,fixed)
        shared.save(dest/"outcomes.json",pairs)
        # Keep evaluation outcomes out of the coordinator and the fitting interface.
        return dict(ok=True,enrolled=True,spec=spec,opening=record["opening"],x=x)

def scored(out,row):
    spec=row["spec"]
    pairs=read(out/spec["stage"]/spec["id"]/"outcomes.json")
    assert len(pairs)==len(spec["futureSeeds"])
    a=b=0.
    failures=[]
    for p in pairs:
        for arm in ("a","b"):
            o=p[arm]
            assert o["result"] in ("1-0","0-1","1/2-1/2")
            if o["failedSide"]:failures.append((arm,o["failedSide"],o["reason"]))
        a+=points(p["a"],spec["side"])
        b+=points(p["b"],spec["side"])
    return dict(a=a,b=b,diff=(b-a)/len(pairs),n=len(pairs),failures=failures)

def cluster_mean(entries):
    cluster=defaultdict(list)
    for key,val in entries:cluster[key].append(val)
    return [statistics.mean(values) for key,values in sorted(cluster.items())]

def grade(out,rows):
    controls=[r for r in rows if r["enrolled"] and r["spec"]["stage"]=="control"]
    main=[r for r in rows if r["enrolled"] and r["spec"]["stage"]=="pilot"]
    train=[r for r in main if fold(r["opening"])!=0]
    val=[r for r in main if fold(r["opening"])==0]
    counts=Counter(r["opening"] for r in train)
    val_groups={r["opening"] for r in val}
    assert val_groups.isdisjoint(counts)
    control_scores=[scored(out,r) for r in controls]
    d=[s["diff"] for s in control_scores]
    p=sum(abs(sum(-v if mask&(1<<i) else v for i,v in enumerate(d)))>=abs(sum(d))
          for mask in range(1<<len(d)))/(1<<len(d))
    missing=[r for r in rows if not r["enrolled"]]
    report=dict(trainingOrigins=len(train),evaluationOrigins=len(val),fitOpenings=len(counts),
                heldOutOpenings=len(val_groups),sameMoveOrigins=len(d),signFlipP=p,
                missing=[r["spec"]["id"] for r in missing],
                prefixFailures=[r["record"] for r in missing if "forfeit" in r["record"].get("reason","")],
                controlFailures=[f for s in control_scores for f in s["failures"]])
    if len(counts)<40 or len(val_groups)<20 or len(d)<6 or p<.05:
        report.update(status="coverage or same-action control gate failed",qualifies=False)
        report["allContinuationFailures"]=[f for r in main for f in scored(out,r)["failures"]]+report["controlFailures"]
        return report
    transport=[scored(out,r) for r in train]
    weights=model.fit([(r["x"],s["diff"],1/counts[r["opening"]]) for r,s in zip(train,transport)])
    shared.save(out/"locked-model.json",weights)
    choices=[dict(key=r["opening"],id=r["spec"]["id"],prediction=model.predict(weights,r["x"])) for r in val]
    shared.save(out/"sealed-choices.json",choices)
    evaluation=[]
    for r,choice in zip(val,choices):
        s=scored(out,r);switched=choice["prediction"]>weights["threshold"]
        evaluation.append(dict(**choice,**s,switch=switched,gain=s["diff"] if switched else 0.,
                               color=r["spec"]["side"],phase=r["spec"]["phase"]))
    shared.save(out/"graded-choices.json",evaluation)
    averages=cluster_mean([(e["key"],e["gain"]) for e in evaluation])
    clean=cluster_mean([(e["key"],e["gain"]) for e in evaluation if not e["failures"]])
    rng=random.Random(2141836201)
    boot=sorted(statistics.mean(rng.choices(averages,k=len(averages))) for _ in range(10000))
    changed=len({e["key"] for e in evaluation if e["switch"]})
    mean=statistics.mean(averages)
    clean_mean=statistics.mean(clean) if clean else None
    # Missing origins have no observable family. Apply the aggregate enrollment rate
    # separately to the held-out estimate instead of assigning them to a known split.
    all_slot=mean*len(main)/sum(r["spec"]["stage"]=="pilot" for r in rows)
    report.update(status="held-out choices graded",changedOpenings=changed,meanGain=mean,oneSided95Lower=boot[499],
                  cleanGain=clean_mean,enrollmentAdjustedGain=all_slot,trainingFailures=[f for s in transport for f in s["failures"]],
                  evaluationFailures=[f for e in evaluation for f in e["failures"]],
                  byColorPhase={f"{c}-{phase}":[e["gain"] for e in evaluation if e["color"]==c and e["phase"]==phase]
                                for c in (0,1) for phase in ("opening","middle","late")},
                  qualifies=bool(changed>=8 and mean>=.04 and boot[499]>0 and clean_mean is not None and clean_mean>0))
    return report

def run(path):
    p=read(path)
    for name,sha in (p["hashes"]|p["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=sha:raise RuntimeError("pinned input changed: "+name)
    out=ROOT/p["output"];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    build.build(out)
    shared.save(out/"build.json",dict(brain=shared.sha(out/"brain"),compiler=subprocess.check_output(["c++","--version"],text=True)))
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    shared.bounded.LANES=alloc["lanes"]
    def worker(spec,lane):
        d=out/spec["stage"]/spec["id"];d.mkdir(parents=True,exist_ok=False)
        shared.save(d/"spec.json",spec)
        receipt=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=p["familyWallSeconds"])
        if receipt["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1800:])
        return read(d/"result.json")
    def publish(r):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(r),file=f)
    for stage,roster in (("qualification",p["qualification"]),("pilot",p["slots"])):
        rows=shared.schedule(roster,alloc["lanes"],worker,publish)
        if len(rows)!=len(roster) or any(not r["ok"] for r in rows):
            shared.save(out/"summary.json",dict(status="integrity failure",stage=stage,failures=[r for r in rows if not r["ok"]]))
            raise RuntimeError("stage stopped")
        if stage=="qualification":shared.save(out/"qualification.json",dict(passed=True,ids=[r["spec"]["id"] for r in rows]))
        else:shared.save(out/"summary.json",grade(out,rows))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)==3:
        dest=Path(sys.argv[2])
        shared.save(dest/"result.json",one(read(path),read(dest/"spec.json"),dest))
    else:
        with compute_slot("V6 prospective paired-return learner"):
            run(path)

