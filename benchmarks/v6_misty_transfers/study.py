"""Compare historically distinct Misty mechanisms on submitted v6, including depletion forks."""
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve import study as archive
from benchmarks.v5_deadline_reserve.ablation import command as actor
from benchmarks.v5_deadline_reserve.contracts import run as deadline_contract
from benchmarks.v6_misty_transfers import build, isolation
import benchmarks.misty_rules_baselines.turn_isolation as original_isolation
import referee

ARMS=("frontier","idle","both")
OPPONENTS=("reserve","frozen","adaptive")
FLAGS=("FOGITOS_V6_FRONTIER","FOGITOS_V6_IDLE","FOGITOS_V6_RELAX_SURVIVAL")
NATIVE_POP_COMMAND=population.command


def switches(arm):
    return dict(zip(FLAGS,map(lambda b:str(int(b)),(arm in ("frontier","both"),arm in ("idle","both"),arm=="relaxed"))))


def command(p,arm,seed,log,rounds=0):
    if arm=="adaptive":return NATIVE_POP_COMMAND(p,arm,seed,log)
    if arm in ("reserve","frozen"):return actor(p,arm,seed,log,rounds)
    assert arm in (*ARMS,"off","relaxed")
    return ["env",*(k+"="+v for k,v in switches(arm).items()),*actor(p,"candidate",seed,log,rounds)]


def qualify(p,out):
    with patch.object(original_isolation,"owned_snapshot",isolation.snapshot):
        shared.save(out/"isolation-contract.json",isolation.contract())
    build.build(p,out)
    shared.save(out/"build.json",dict(brain=shared.sha(out/"brain"),sources={f.name:shared.sha(f) for f in (out/"sources").iterdir()}))
    probe=out/"contracts"
    subprocess.run(["c++","-O2","-std=c++17","-pthread","-I",out/"sources",build.HERE/"contracts.cpp","-o",probe],check=True)
    for arm in ("off",*ARMS,"relaxed"):
        subprocess.run([probe],env=os.environ|switches(arm),check=True,timeout=30)
    parity={}
    keys=("move","positions","rootWorlds","strategy","iterations","expansions")
    for arm in ("reserve","off","idle"):
        log=out/(arm+".jsonl")
        game=referee.run_match(command(p,arm,p["safetySeed"],log,4),[sys.executable,str(ROOT/"vendor/mit-starter/baseline.py"),"--seed","483"],max_plies=12)
        ts=list(map(json.loads,log.read_text().splitlines()))
        assert not game.get("failedSide") and len(ts)>=3
        parity[arm]=[{k:r[k] for k in keys} for r in ts]
    assert parity["reserve"]==parity["off"]==parity["idle"]
    with patch.dict(os.environ,switches("both")):
        interrupt=deadline_contract(out/"brain",ROOT/p["stockfish"])
    shared.save(out/"qualification.json",dict(fixedWorkParity=parity["off"],deadline=interrupt,mechanicalFixtures=True))


def specs(p,stage):
    if stage=="continuation":
        return [dict(id=f"{case['seed']}-{arm}",stage=stage,seed=case["seed"],arm=arm,opponent="plain",
                     color=case["side"]) for case in p["cases"] for arm in ("reserve","idle")]
    cells=[(arm,opp) for arm in ARMS for opp in OPPONENTS]
    cells.extend([("reserve","frozen"),("reserve","adaptive"),("reserve","relaxed")])
    first=p["safetySeed"] if stage=="safety" else p["firstSeed"]
    count=1 if stage=="safety" else 12
    return [dict(id=f"{arm}-{opp}-{seed}-{side}",stage=stage,seed=seed,color=side,arm=arm,opponent=opp)
            for arm,opp in cells for seed in range(first,first+count) for side in population.SIDES]


def play(p,d):
    s=json.loads((d/"spec.json").read_text())
    with patch.object(original_isolation,"owned_snapshot",isolation.snapshot),patch.object(original_isolation,"GroupControl",isolation.PreserveStops):
        if s["stage"]=="continuation":
            def fork_cmd(plan,role,seed,log,laboratory=False,rounds=0):
                if role=="plain":
                    return [sys.executable,"-Bu",str(ROOT/"benchmarks/v5_deadline_reserve/player.py"),"--brain",str(ROOT/plan["reserveBrain"]),"--engine",str(ROOT/plan["stockfish"]),"--role","plain","--seed",str(seed),"--rounds",str(rounds),"--metrics",str(log),"--laboratory"]
                return command(plan,role,seed,log,rounds)+["--laboratory"]
            with patch.object(archive,"cmd",fork_cmd):archive.play(p,d)
        else:
            with patch.object(population,"command",command):population.play(p,d)
    row=json.loads((d/"score.json").read_text())
    assert row["ok"] and row["points"] in (0,.5,1)
    with gzip.open(d/"replay.json.gz","rt") as f:g=json.load(f)
    assert g["result"] in ("1-0","0-1","1/2-1/2")
    opponent=population.SIDES[1-population.SIDES.index(s["color"])]
    for side,arm in ((s["color"],s["arm"]),(opponent,s["opponent"])):
        if arm not in (*ARMS,"relaxed"):continue
        with gzip.open(d/(side+".jsonl.gz"),"rt") as f:rows=list(map(json.loads,f))
        samples=[r for r in rows if "frontierOn" in r]
        assert all(tuple(int(r[k]) for k in ("frontierOn","idleOn","relaxOn"))==tuple(map(int,switches(arm).values())) for r in samples)
        assert samples or row["failedSide"] or all(r.get("decisionSource")=="deadline" for r in rows)
        row["telemetry"+side]=dict(
            turns=len(rows),workerReports=len(samples),searched=sum(r.get("decisionSource")=="search" for r in rows),
            completedRedirects=sum(r.get("exchangeCompleted",0) for r in samples),
            exchangeTurns=sum(r.get("exchangeCompleted",0)>0 for r in samples),
            **{k:max((r.get(k,0) for r in samples),default=0) for k in ("idleOpportunities","idleCalls","idleRecovered","idleSeconds","terminalCheckBypasses")})
    shared.save(d/"score.json",row)


def score(p,rows,forks):
    def cell(a,o):return [r for r in rows if (r["arm"],r["opponent"])==(a,o)]
    def points(rs):return sum(r["points"] for r in rs)
    def activations(rs,k):return sum(r.get("telemetry"+r["color"],{}).get(k,0)>0 for r in rs)
    panels={}
    for a,o in {(r["arm"],r["opponent"]) for r in rows}:
        g=cell(a,o);assert len(g)==24 and len({(r["seed"],r["color"]) for r in g})==24
        panels[a+"/"+o]=dict(**shared.stats(g),redirectGames=activations(g,"completedRedirects"),
                              idleGames=activations(g,"idleCalls"),rescueGames=activations(g,"idleRecovered"))
    ranked=[]
    for arm in ARMS:
        direct=cell(arm,"reserve")
        groups=[cell(arm,o) for o in OPPONENTS]
        matched=[sum(r["points"] for o in OPPONENTS[1:] for r in cell(arm,o) if r["seed"]==s)
                -sum(r["points"] for o in OPPONENTS[1:] for r in cell("reserve",o) if r["seed"]==s)
                for s in sorted({r["seed"] for r in direct})]
        rng=random.Random(17995)
        boot=sorted(sum(rng.choices(matched,k=len(matched))) for _ in range(4000))
        panels[arm+"/population-delta"]=dict(points=sum(matched),paired95Points=[boot[99],boot[3899]])
        acted=(arm=="idle" or any(activations(g,"completedRedirects") for g in groups)) and (
            arm=="frontier" or any(activations(g,"idleRecovered") for g in groups))
        if (acted and points(direct)>=15 and sum(matched)>0 and all(points(cell(arm,o))>=points(cell("reserve",o))-2 for o in OPPONENTS[1:])
            and all(not r["failedSide"] for g in groups for r in g) and all(not r["failedSide"] for o in OPPONENTS[1:] for r in cell("reserve",o))):
            ranked.append((sum(matched),points(direct),-ARMS.index(arm),arm))
    by_seed={r["seed"]:{a:next(x for x in forks if x["arm"]==a and x["seed"]==r["seed"]) for a in ("reserve","idle")} for r in forks}
    changes=[g["idle"]["points"]-g["reserve"]["points"] for g in by_seed.values()]
    return dict(panels=panels,selectedForFreshReplication=max(ranked)[-1] if ranked else None,
                historicalForks=dict(pairs=len(changes),improved=sum(x>0 for x in changes),worse=sum(x<0 for x in changes),pointDelta=sum(changes),
                    exercised=activations([r for r in forks if r["arm"]=="idle"],"idleCalls"),
                    extraRecoveries=activations([r for r in forks if r["arm"]=="idle"],"idleRecovered")),
                unfinishedConfirmation=True)


def run(path,p):
    for f,h in (p["hashes"]|p["remoteHashes"]).items():assert shared.sha(ROOT/f)==h,f
    out=ROOT/p["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc);shared.bounded.LANES=alloc["lanes"]
    qualify(p,out)
    for name in ("slots","startup-slots"):
        (out/name).mkdir()
        for i in range(6):(out/name/str(i)).touch()
    def one(spec,lane):
        d=out/spec["stage"]/spec["id"];d.mkdir(parents=True);shared.save(d/"spec.json",spec)
        rc=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=3600)
        if rc["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1600:])
        return json.loads((d/"score.json").read_text())
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(row),file=f)
        print(row.get("id",row.get("spec")),row.get("points"),row.get("error",""),flush=True)
    for stage in ("safety","main"):
        tasks=specs(p,"safety") if stage=="safety" else specs(p,"continuation")+specs(p,"match")
        random.Random(p["firstSeed"]+int(stage=="main")).shuffle(tasks)
        rows=shared.schedule(tasks,alloc["lanes"],one,publish)
        assert len(rows)==len(tasks) and all(r["ok"] for r in rows)
        if stage=="safety":assert all(not r["failedSide"] for r in rows)
        else:shared.save(out/"summary.json",score(p,[r for r in rows if r["stage"]=="match"],[r for r in rows if r["stage"]=="continuation"]))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=json.loads(path.read_text())
    if len(sys.argv)>2:play(p,Path(sys.argv[2]))
    else:
        with compute_slot(p["id"]):run(path,p)
