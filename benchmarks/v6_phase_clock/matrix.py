"""Run and audit the submitted-v6 two-factor clock experiment."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve.ablation import command as release
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_phase_clock import build, contracts


def schedule(p):
    return [dict(id=f"{arm}-{seed}-{color}",stage="match",arm=arm,opponent="reserve",seed=seed,color=color)
            for seed in range(p["firstSeed"],p["firstSeed"]+p["pairs"]) for color in population.SIDES for arm in p["arms"]]


def command(p,arm,seed,log,rounds=0):
    if arm=="reserve":
        return release(p,"reserve",seed,log,rounds)
    if arm not in p["arms"]:
        raise ValueError(arm)
    budget=arm in ("belief","both")
    opening=arm in ("opening","both")
    argv=release(p,"candidate",seed,log,rounds)
    if budget:
        argv[argv.index(str(ROOT/"benchmarks/v5_deadline_reserve/player.py"))]=str(Path(__file__).with_name("player.py"))
    return ["env",f"FOW_PHASE_BELIEF={int(budget)}",f"FOW_PHASE_OPENING={int(opening)}","FOW_PHASE_DIGEST=0",*argv]


def linux_game(p,dest):
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot), patch.object(turn_isolation,"GroupControl",isolation.PreserveStops), patch.object(population,"command",command):
        population.play(p,dest)
    row=json.loads((dest/"score.json").read_text())
    logfile=dest/(row["color"]+".jsonl.gz")
    traces=[]
    if logfile.exists():
        with gzip.open(logfile,"rt") as f:
            traces=[json.loads(line) for line in f]
    sliced=row["arm"] in ("both","belief")
    opening=row["arm"] in ("both","opening")
    for t in traces:
        assert ("beliefAllowance" in t)==sliced
        if t.get("decisionSource")=="search":
            expected=1+3*max(0,(21-t["decision"])/20)*min(1,max(0,(t["bank"]-20)/40)) if opening else 1
            assert abs(t["refinementCeiling"]-expected)<1e-5
            if sliced:
                assert t["latestBelief"]==t["decision"] and t["backlog"]==0
    row["timing"]=dict(turns=len(traces),resumed=sum(t.get("resumed",0) for t in traces),
        stale=sum(t.get("discardedStale",0) for t in traces),
        maxBacklog=max((t["backlog"] for t in traces),default=0),
        minBank=min((t["bank"] for t in traces),default=None),
        earlyReplySeconds=[t["replySeconds"] for t in traces if t["decision"]<=10],
        laterReplySeconds=[t["replySeconds"] for t in traces if t["decision"]>10])
    shared.save(dest/"score.json",row)


def interval(values):
    rand=random.Random(1948612100)
    estimates=sorted(statistics.fmean(rand.choices(values,k=len(values))) for _ in range(5000))
    return dict(estimate=statistics.fmean(values),paired95=[estimates[124],estimates[4874]])


def summarize(p,rows):
    assert len(rows)==len({r["id"] for r in rows})==96 and {x["id"] for x in schedule(p)}=={r["id"] for r in rows}
    panels={}
    pairs={}
    for arm in p["arms"]:
        cell=[r for r in rows if r["arm"]==arm]
        pair=[sum(r["points"] for r in cell if r["seed"]==s)/2 for s in range(p["firstSeed"],p["firstSeed"]+p["pairs"])]
        pairs[arm]=pair
        sources=Counter()
        for r in cell:
            sources.update(r["candidateSources"])
        def median(key):
            vals=[v for r in cell for v in r["timing"][key]]
            return statistics.median(vals) if vals else None
        panels[arm]=dict(points=sum(r["points"] for r in cell),games=len(cell),
            wdl=[sum(r["points"]==v for r in cell) for v in (1,.5,0)],
            ownForfeits=sum(r["failedSide"]==r["color"] for r in cell),forfeits=sum(bool(r["failedSide"]) for r in cell),
            score=interval(pair),sources=dict(sources),resumed=sum(r["timing"]["resumed"] for r in cell),
            peakBacklog=max(r["timing"]["maxBacklog"] for r in cell),
            minStartBank=min((r["timing"]["minBank"] for r in cell if r["timing"]["minBank"] is not None),default=None),
            earlyMedianSeconds=median("earlyReplySeconds"),laterMedianSeconds=median("laterReplySeconds"))
    effects={k:[] for k in ("belief","opening","interaction")}
    for c,b,o,x in zip(*(pairs[a] for a in ("control","belief","opening","both")),strict=True):
        effects["belief"].append(((b-c)+(x-o))/2)
        effects["opening"].append(((o-c)+(x-b))/2)
        effects["interaction"].append(x-o-b+c)
    eligible=[a for a,s in panels.items() if a!="control" and s["points"]>=15 and s["forfeits"]==0 and s["points"]>panels["control"]["points"]]
    return dict(games=len(rows),panels=panels,effects={k:interval(v) for k,v in effects.items()},eligibleForFreshTest=eligible)


def run(path,p):
    for name,digest in {**p["hashes"],**p["remoteHashes"]}.items():
        if shared.sha(ROOT/name)!=digest:
            raise ValueError("Input mismatch: "+name)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    binary=build.build(ROOT/p["base"],out)
    shared.save(out/"build.json",dict(binary=shared.sha(binary),source=shared.sha(out/"sources/brain.cpp"),
                                    opponent=shared.sha(ROOT/p["reserveBrain"]),protocol=shared.sha(path)))
    report=contracts.run(binary,ROOT/p["reserveBrain"],ROOT/p["stockfish"])
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot):
        report["isolation"]=isolation.contract()
    shared.save(out/"qualification.json",report)
    allocation=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    def worker(spec,lane):
        dest=out/"match"/spec["id"]
        dest.mkdir(parents=True)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(dest)],dest/"worker",lane,timeout=3600)
        if rec["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
        return json.loads((dest/"score.json").read_text())
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)
    tasks=schedule(p)
    assert len(tasks)==len({s["id"] for s in tasks})==96
    random.Random(p["firstSeed"]).shuffle(tasks)
    rows=shared.schedule(tasks,allocation["lanes"],worker,publish)
    if len(rows)!=96 or not all(r["ok"] for r in rows):
        raise RuntimeError("Inspect closed.jsonl for infrastructure failure")
    shared.save(out/"summary.json",summarize(p,rows))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_bytes())
    if len(sys.argv)==3:
        linux_game(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(path,plan)
