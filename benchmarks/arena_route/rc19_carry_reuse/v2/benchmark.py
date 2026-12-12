"""Fixed-work RC19 private-history semantic checks followed by paired timing."""
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import runpy
import shutil
from statistics import mean, median
import subprocess
import sys
import time
from types import SimpleNamespace


HERE=Path(__file__).resolve().parent
RUNS=HERE.parent
AUDIT=RUNS/"rc18-carry-selection-audit-20261201-v1"
ROOT=RUNS.parent
BASE=ROOT/"release/v11-rc12c"
PKG=HERE/"instrumented"
STOCK=HERE/"neutral"
ARCHIVE=RUNS/"rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19"
BASE_SHA="e52e9c333c926f580224cb5f3aeebc6c40a16fb3120261575af5eca85b5497ad"
FEATURES=("positions","iterations","expansions","rootWorlds","carriedWorlds","freshWorlds","droppedOnPath",
          "droppedOffPath","infosets","engineBoards","engineFailures","stockfishCalls","strategy",
          "kingRiskSample","kingRiskWhole","benchChoice","benchPrepare","choice","benchWitness")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name,value):
    with (HERE/name).open("x") as f: json.dump(value,f,indent=2)


def replay(case,mode,stage):
    recording=mode=="record"
    reference=mode=="reference"
    witness=stage!="timing"
    pkg=STOCK if recording or reference else PKG
    sys.path.insert(0,str(pkg))
    sys.path.insert(1,str(AUDIT))
    import player
    from enroll import private_turns
    os.chdir(pkg)
    os.environ.update(runpy.run_path(str(pkg/"launch.py"))["DEFAULTS"])
    os.environ.update(FOW_STREAMED_SEARCH="0",FOW_TACTICAL32="tactical",FOW_BELIEF_THREADS="1",
                      FOW_ENGINE_SECONDS="30",FOW_CARRY_BENCH=str(case["seq"]-1),
                      FOW_CARRY_TRANSITIONS=str(int(mode=="on")),FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(pkg/"benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_MODEL=str(pkg/"model"),OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    if not recording:
        os.environ["FOW_CAP_SCHEDULE"]=str(HERE/(case["id"]+".caps"))
        os.environ["FOW_CAP_WITNESS"]="1"
    if witness:os.environ["FOW_CARRY_WITNESS"]="1"
    if not runpy.run_path(str(pkg/"thp_policy.py"))["configure"](allow_unsupported=False)["disabled"]:
        raise ValueError("Could not disable huge pages")
    turns=private_turns(ARCHIVE,case)
    args=SimpleNamespace(brain=str(pkg/"bin/brain"),engine=str(pkg/"bin/stockfish14"),
                         seed=4124000001+case["pair"],rounds=4)
    worker=player.Worker(args,"candidate",case["color"][0])
    evidence=[];clocks=[];activity=[];observations=[]
    try:
        for seq,t in enumerate(turns,1):
            start=time.monotonic()
            end=start+t["bank"]-min(2.,t["bank"]/4)
            worker.send(player.wire(seq,"-",t["move"],t["bank"],end,t["views"]))
            m=worker.read(end)
            elapsed=time.monotonic()-start
            if not m or (m["seq"],m["choice"])!=(seq,t["move"]):
                raise ValueError(("Clock, private replay or selected action",case["id"],seq))
            obs=[]
            for index, token in enumerate(m["capViews"].split()):
                view,cap,signature=token.split(":")
                if int(view)!=index or int(cap)<=0 or (signature=="-")!=recording:raise ValueError(("bad per-view receipt",seq,token))
                if not recording and len(signature.split("/"))!=2:raise ValueError(("missing state or weight signature",token))
                obs.append(dict(index=index,cap=int(cap),signature=signature))
            if len(obs)!=len(t["views"]):raise ValueError(("missing private views",seq))
            observations.append(obs)
            evidence.append({k:m[k] for k in FEATURES if k in m})
            if seq>=len(turns)-1:
                clocks.append(dict(wall=elapsed,construct=m.get("constructionSeconds",0),search=m.get("searchSeconds",0),
                                   bank=t["bank"],rss=m.get("residentMiB",0)))
                activity.append({k:v for k,v in m.items() if k.startswith("transition")})
    finally:worker.close()
    if sum(bool(x.get("benchPrepare")) for x in evidence)!=1 or not evidence[-2].get("benchPrepare"):
        raise ValueError("Preparation did not run on the intended prior turn")
    if witness and not all(x.get("benchWitness") for x in evidence[-2:]):
        raise ValueError("Missing full root witness on a measured decision")
    return dict(observations=observations,evidence=evidence,clocks=clocks,activity=activity,childPeakKiB=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


def main():
    p=json.loads((HERE/"plan.json").read_text())
    if HERE.name!=p["id"] or any(k.startswith("FOW_") for k in os.environ):raise ValueError("Context mismatch")
    subprocess.run(["sha256sum","--quiet","-c","sources.sha256"],cwd=HERE,check=True)
    for n,h in p["dependencies"].items():
        if digest(ROOT/n)!=h:raise ValueError(("Dependency mismatch",n))
    decision=json.loads((HERE/"prior-decision.json").read_text())
    if not decision["qualifiedForControlledExperiment"]:raise ValueError("Incidence gate closed")
    if json.loads(subprocess.check_output([sys.executable,"-B",HERE/"prior-report.py",AUDIT],text=True))!=decision:
        raise ValueError("Remote 24-case incidence receipts disagree with prior decision")
    signed=json.loads((HERE/"inputs.json").read_text())
    if len(signed)!=48 or any(digest(ARCHIVE/name)!=h for name,h in signed.items()):raise ValueError("Private inputs changed")
    originals=json.loads((AUDIT/"enrollment.json").read_text())["cases"]
    if len(originals)!=24 or len({x["id"] for x in originals})!=24:raise ValueError("Unexpected panel")
    sys.path.insert(0,str(RUNS/"rc13-clock-validation-20261130-v1/capacity"))
    from capacity import available, trial
    from cap_install import prepare
    trial.verify(BASE,BASE_SHA)
    slots=[]
    while not slots:
        slots=available(1,[])
        if not slots:time.sleep(15)
    lane,handles=slots[0]
    os.sched_setaffinity(0,lane)
    save("start.json",dict(pid=os.getpid(),cpus=lane,panel=originals,started=time.time()))
    def run(*args,override=None):
        env=os.environ.copy();env.update(override or {})
        return subprocess.check_output(["prlimit","--as=8589934592","--","timeout","--kill-after=5s","10m",
                                        *map(str,args)],cwd=HERE,env=env,text=True)
    try:
        for pkg,reuse in [(STOCK,False),(PKG,True)]:
            shutil.copytree(BASE,pkg,ignore=shutil.ignore_patterns("__pycache__"))
            prepare(pkg,reuse)
            run("c++","-O3","-pthread","-std=c++17",pkg/"native/brain.cpp","-o",pkg/"bin/brain")
        run("c++","-O3","-pthread","-std=c++17","-I",PKG/"native",HERE/"fixture.cpp","-o",HERE/"fixture")
        fixture=run(HERE/"fixture").strip()
        run("c++","-O2","-pthread","-std=c++17","-I",PKG/"native",HERE/"cap_fixture.cpp","-o",HERE/"cap-fixture")
        cap_fixture=run(HERE/"cap-fixture",HERE/"cap-fixture-input.txt").strip()
        parity=RUNS/"rc13-castling-leaf-repair-20261130-v1"
        stock=json.loads(run(trial.PY,"-B",parity/"parity.py",BASE,parity/"parity"))
        off=json.loads(run(trial.PY,"-B",parity/"parity.py",PKG,parity/"parity",override={"FOW_CARRY_TRANSITIONS":"0"}))
        neutral=json.loads(run(trial.PY,"-B",parity/"parity.py",STOCK,parity/"parity"))
        if not stock==off==neutral or sum(map(len,stock.values()))!=6:raise ValueError("Original stock/disabled package parity failed")
        save("qualification.json",dict(sha256={k:digest(PKG/k) for k in ["bin/brain","bin/stockfish14","model/policy.bin"]},
              stockBrain=digest(BASE/"bin/brain"),neutralBrain=digest(STOCK/"bin/brain"),stockPackage=BASE_SHA,fixture=fixture,capFixture=cap_fixture,parity=off))
        def run_case(case,mode,stage):
            return json.loads(run(trial.PY,"-B",HERE/"benchmark.py","replay",str(case["pair"]),mode,stage))

        def schedule(receipt):
            return [[view["cap"] for view in turn] for turn in receipt["observations"]]

        def require_same(case,arm,stage,field,a,b):
            for j,(left,right) in enumerate(zip(a,b),1):
                if left!=right:
                    keys=([k for k in left.keys()|right.keys() if left.get(k)!=right.get(k)]
                          if isinstance(left,dict) else [])
                    raise ValueError(("fixed-input drift",case,arm,stage,field,j,keys))
            if len(a)!=len(b):raise ValueError(("private prefix length mismatch",case,arm,stage,field))

        references={}
        rows=[]
        for rep in range(6):
            stage="semantic" if rep==0 else "timing"
            for i,c in enumerate(originals):
                key=c["id"]
                if rep==0:
                    trial.write(HERE/"progress.json",dict(stage="record",compared=len(rows),case=key))
                    recorded=run_case(c,"record","semantic")
                    save(key+"-record.json",recorded)
                    with (HERE/(key+".caps")).open("x") as f:
                        for j,group in enumerate(schedule(recorded),1):
                            for ordinal,cap in enumerate(group):f.write(f"{j} {ordinal} {cap}\n")
                    save(key+"-schedule-identity.json",dict(
                        sha256=digest(HERE/(key+".caps")),privatePrefix=c["id"],
                        turns=len(recorded["observations"]),views=sum(map(len,recorded["observations"])),
                        source= digest(HERE/(key+"-record.json"))))
                    reference=run_case(c,"reference","semantic")
                    save(key+"-reference.json",reference)
                    require_same(key,"reference","semantic","capacity",schedule(recorded),schedule(reference))
                    require_same(key,"reference","semantic","stockSearch",recorded["evidence"],reference["evidence"])
                    references[key]=reference
                reference=references[key]
                frozen=json.loads((HERE/(key+"-schedule-identity.json")).read_text())
                if frozen["sha256"]!=digest(HERE/(key+".caps")):raise ValueError(("modified cap schedule",key))
                kind=["off","on"] if (rep+i)%2==0 else ["on","off"]
                arms={}
                for arm in kind:
                    arms[arm]=run_case(c,arm,stage)
                    save(f"{key}-{rep}-{arm}.json",arms[arm])
                    require_same(key,arm,stage,"capAndOrderedBoardsAndWeights",reference["observations"],arms[arm]["observations"])
                    expected=reference["evidence"] if rep==0 else [dict(t,benchWitness="") for t in reference["evidence"]]
                    require_same(key,arm,stage,"stockSearch",expected,arms[arm]["evidence"])
                file=f'{c["id"]}-{rep}.json'
                note=dict(case=c["id"],stratum=c["stratum"],stage=stage,rep=rep,order=kind,arms=arms)
                save(file,note)
                for j,(a,b) in enumerate(zip(arms["off"]["evidence"],arms["on"]["evidence"]),1):
                    if a!=b:raise ValueError(("Fixed-work parity drift",file,j,[k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)]))
                rows.append(note)
                trial.write(HERE/"progress.json",dict(stage=stage,rep=rep,compared=len(rows),last=c["id"]))
            if rep==0:
                hits=sum(x["arms"]["on"]["activity"][-1].get("transitionHits",0) for x in rows)
                save("semantic.json",dict(cases=len(rows),verified=True,rootHits=hits))
                if hits==0:
                    save("decision.json",dict(qualified=False,reason="No eligible cache hit in replay"));return
        panel={}
        for stratum in ("representative","pressure"):
            games=[]
            for c in originals:
                if c["stratum"]!=stratum:continue
                own=[r for r in rows if r["rep"] and r["case"]==c["id"]]
                wall=lambda arm,r:sum(t["wall"] for t in r["arms"][arm]["clocks"])
                savings=[wall("off",r)-wall("on",r) for r in own]
                games.append(dict(case=c["id"],off=median(wall("off",r) for r in own),on=median(wall("on",r) for r in own),
                                  saved=median(savings),hits=[r["arms"]["on"]["activity"][-1].get("transitionHits",0) for r in own]))
            values=[g["saved"] for g in games]
            rng=random.Random(12022026);boot=sorted(mean(rng.choices(values,k=len(values))) for _ in range(10000))
            panel[stratum]=dict(cases=games,meanSavedSeconds=mean(values),ci95=[boot[250],boot[9749]],
                                fraction=mean(values)/mean(g["off"] for g in games))
        s=panel["representative"]
        save("decision.json",dict(panel=panel,qualified=s["ci95"][0]>0 and s["fraction"]>=.02))
    finally:
        for h in handles:h.close()


if __name__=="__main__":
    if len(sys.argv)>1:
        c=next(c for c in json.loads((AUDIT/"enrollment.json").read_text())["cases"] if c["pair"]==int(sys.argv[2]))
        print(json.dumps(replay(c,sys.argv[3],sys.argv[4])))
    else:
        try:main()
        except Exception as exc:
            save("error.json",dict(error=repr(exc)));raise
