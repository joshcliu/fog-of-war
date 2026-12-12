"""Compare a behavior-informed gadget entry prior against dormant v7 on matched natural games."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from statistics import mean
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_compiled_view import field as infrastructure

bank, jobs, read, save, digest = infrastructure.bank, infrastructure.jobs, infrastructure.read, infrastructure.save, infrastructure.digest


def launch(p,s,focal,seed,log):
    if not focal:
        return infrastructure.launch(p,s,False,seed,log)
    argv=jobs.actor(p,log,seed,ROOT/p["output"]/"brain")
    argv.insert(1,"FOGITOS_BEHAVIORAL_TABLE="+(str(ROOT/p["table"]) if s["arm"]=="weighted" else ""))
    return argv


def play(p,dest):
    spec=read(dest/"spec.json")
    original=bank.matches.referee.run_match
    ordinary_audit=bank.audit_game
    def run_game(*args,**kwargs):
        game=original(*args,**kwargs)
        if spec["opponent"]=="auxiliary":
            other="black" if spec["color"]=="white" else "white"
            log=dest/(other+".jsonl")
            if log.is_file():
                raw=log.read_bytes()
                with gzip.open(dest/(other+"-raw.jsonl.gz"),"xb") as f:
                    f.write(raw)
                with log.open("w") as f:
                    for line in raw.splitlines():
                        r=json.loads(line)
                        assert type(r["fallback"]) is bool and r["clockAtPrompt"]>=0
                        r.update(bank=r["clockAtPrompt"],decisionSource="fallback" if r["fallback"] else "search")
                        print(json.dumps(r),file=f)
        return game
    def audit(plan,folder,s,table):
        r=ordinary_audit(plan,folder,s,table)
        path=folder/(s["color"]+".jsonl.gz")
        rows=bank.traces(path) if path.exists() else []
        with gzip.open(folder/"replay.json.gz","rt") as f:
            frames=json.load(f)["frames"]
        accepted=len(frames[int(s["color"]=="black")+1::2])
        rows=rows[:accepted]
        for t in rows:
            expected=s["arm"]=="weighted" and t["decisionSource"]=="search" and t["decision"]<=11
            assert ("entryApplied" in t)==expected and ("entryKey" in t)==expected
            assert not t.get("entryApplied") or (t["entryKey"] and 0<=t["entryMassMoved"]<=.5+1e-7)
        with gzip.open(folder/"isolation.json.gz","rt") as f:
            events=json.load(f)
        extra=[e for e in events if "extensionSeconds" in e]
        assert len(extra)==sum("controlError" in e for e in events)
        assert not any(e.get("unresolvedStop") for e in events)
        assert all(all(t["state"] in ("T","t","Z") for t in e["processes"]) for e in extra)
        for k in ("addedSeconds","addedTurns","ordinaryTurns"):
            r.pop(k)
        return dict(r,accepted=accepted,missingTrace=accepted-len(rows),extendedStops=len(extra),
            keyed=sum(t.get("entryKey",False) for t in rows),
            applied=sum(t.get("entryApplied",False) for t in rows),
            massMoved=sum(t.get("entryMassMoved",0.) for t in rows),
            endBank=frames[-1]["clocks"][int(s["color"]=="black")])
    with patch.object(bank.matches.referee,"run_match",run_game), \
            patch.object(infrastructure.isolation,"PreserveStops",infrastructure.PatientStops), \
            patch.object(bank,"launch_argv",launch),patch.object(bank,"audit_game",audit):
        bank.play(p,dest,{})


def score(p, rows, stage):
    expected={r["id"]:r for r in infrastructure.roster(p,stage)}
    assert len(expected)==len(rows)==len({r["id"] for r in rows})
    pairs=defaultdict(dict)
    for r in rows:
        assert all(r[k]==v for k,v in expected[r["id"]].items())
        pairs[r["opponent"],r["seed"],r["color"]][r["arm"]]=r["points"]
    totals={};gains={};groups={};interval=None
    for o in p["opponents"]:
        totals[o]={a:sum(r["points"] for r in rows if r["arm"]==a and r["opponent"]==o) for a in p["arms"]}
        seeds=sorted({s for opponent,s,c in pairs if opponent==o})
        groups[o]=[mean(pairs[o,s,c]["weighted"]-pairs[o,s,c]["off"] for c in ("white","black")) for s in seeds]
        gains[o]=mean(groups[o])
    failed=[r["id"] for r in rows if r["forfeit"]]
    activity={c:sum(r["applied"] for r in rows if r["arm"]=="weighted" and r["color"]==c) for c in ("white","black")}
    advance=not failed and all(activity.values())
    if stage=="match":
        rng=random.Random(p["bootstrapSeed"])
        samples=sorted(mean(mean(rng.choices(v,k=len(v))) for v in groups.values()) for _ in range(10000))
        interval=[samples[249],samples[9749]]
        advance=advance and mean(gains.values())>=.05 and interval[0]>0 and gains["v7"]>0 and min(gains.values())>=0 and totals["v7"]["weighted"]>p["pairsPerOpponent"]
    return dict(games=len(rows),points=totals,gains=gains,paired95=interval,fieldGain=mean(gains.values()),forfeits=failed,
                applied=activity,sourceCounts={a:{key:sum(r["sources"].get(key,0) for r in rows if r["arm"]==a)
                for key in sorted({k for r in rows for k in r["sources"]})} for a in p["arms"]},advance=bool(advance))


def run(p,path):
    assert bank.state()==1
    for f,h in (p["hashes"]|p["remoteHashes"]).items():
        assert digest(ROOT/f)==h,f
    local=ROOT/p["qualification"]
    assert read(local/"result.json")["qualifies"] and digest(ROOT/p["table"])==read(local/"build.json")["table"]
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    src=out/"sources"
    shutil.copytree(ROOT/p["frozenExperiment"]/"sources",src)
    for name in ("search.hpp","brain.cpp","entry.hpp","entry_contract.cpp"):
        shutil.copyfile(local/"sources"/name,src/name)
    pins=read(local/"build.json")["sources"]
    assert all(digest(src/f)==h for f,h in pins.items())
    for source,dest in (("entry_contract.cpp","contract"),("brain.cpp","brain")):
        subprocess.run(["c++","-std=c++17","-O3","-pthread",src/source,"-o",out/dest],check=True)
    subprocess.run([out/"contract"],check=True)
    archived=ROOT/".build"/p["id"]
    bank.unpack(ROOT/p["mistyArchive"],archived,p["remoteHashes"][p["mistyArchive"]])
    shim=archived/"benchmarks/misty_deadline_contract/adapter.py"
    code=bank.replace(shim.read_text(),"        self.own=chosen\n",'        row["decisionSource"]=row["source"]\n        self.own=chosen\n')
    compile(code,str(shim),"exec");shim.write_text(code)
    build=dict(brain=digest(out/"brain"),contract=digest(out/"contract"),adapter=digest(shim),table=digest(ROOT/p["table"]),sources=pins)
    save(out/"build.json",build)
    alloc=bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=bank.shared.bounded.LANES=alloc["lanes"]
    save(out/"allocation.json",alloc)
    def check(i):
        d=out/"isolation"/str(i)
        d.mkdir(parents=True)
        return bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",d],d/"worker",i,timeout=90)["returncode"]==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        checks=list(pool.map(check,range(len(lanes))))
    save(out/"isolation"/"result.json",dict(passed=checks,cycles=40))
    assert all(checks)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    for side in ("white","black"):
        d=out/"parity"/side; d.mkdir(parents=True)
        save(d/"result.json",jobs.probe(p,d,dict(stage="parity",white=side=="white",seed=p["probeSeed"])))
    for stage in ("safety","match"):
        with patch.object(jobs,"__file__",__file__):
            rows=jobs.execute(p,path,stage,infrastructure.roster(p,stage),lanes)
        summary=score(p,rows,stage)
        save(out/(stage+"-summary.json"),summary)
        assert digest(out/"brain")==build["brain"] and digest(ROOT/p["table"])==build["table"]
        if stage=="match" or not summary["advance"]:
            save(out/"result.json",dict(stage=stage,summary=summary))
            break


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(p["id"]):
            run(p,path)
    elif sys.argv[2]=="--lane":
        with patch.object(infrastructure.isolated_bank_study,"ObservedStops",infrastructure.PatientStops):
            infrastructure.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(p,Path(sys.argv[2]))
