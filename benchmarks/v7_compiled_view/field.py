"""Qualify v7's compiled view on Linux, then admit paired games only on success."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model import d4_allocation_study as jobs
from benchmarks.greek_gift_model.repertoire_isolation import PatientStops
from benchmarks.misty_validation.contracts import command_for
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v7_compiled_view import study
from benchmarks.v7_opening_clocks import bank_playing as bank
from benchmarks.v7_opening_clocks import isolated_bank_study

read, save, digest = bank.read, bank.shared.save, study.sha


def roster(p, stage):
    first = p["firstSeed"] if stage == "match" else p["safetySeed"]
    count = p["pairsPerOpponent"] if stage == "match" else 1
    rows = []
    for j, rival in enumerate(p["opponents"]):
        for n in range(count):
            seed = first + j * 1000 + n
            for color in ("white", "black"):
                for arm in p["arms"]:
                    rows.append(dict(id=f"{rival}-{seed}-{color}-{arm}", stage=stage, seed=seed,
                                     arm=arm, opponent=rival, color=color, workers=0,
                                     whiteSeed=seed+1000000*(n%2), blackSeed=seed+1000000*(1-n%2)))
    return rows


def score(p, rows, stage):
    expected = {r["id"]:r for r in roster(p,stage)}
    assert len(rows) == len(expected) == len({r["id"] for r in rows})
    seats, panels = defaultdict(dict), defaultdict(list)
    for row in rows:
        assert all(row[k] == v for k,v in expected[row["id"]].items())
        seats[row["opponent"],row["seed"],row["color"]][row["arm"]] = row["points"]
        panels[row["opponent"],row["arm"]].append(row)
    by_pair = defaultdict(lambda: defaultdict(list))
    for (rival,seed,_), arms in seats.items():
        by_pair[rival][seed].append(arms["compiled"] - arms["off"])
    assert all(len(v) == 2 for panel in by_pair.values() for v in panel.values())
    differences = {r:[mean(v) for _,v in sorted(panel.items())] for r,panel in by_pair.items()}
    gains = {r:mean(v) for r,v in differences.items()}
    total = mean(gains.values())
    points = {r:{arm:sum(x["points"] for x in panels[r,arm]) for arm in p["arms"]} for r in p["opponents"]}
    failures = [r["id"] for r in rows if r["forfeit"]]
    telemetry = {}
    for (rival,arm), group in panels.items():
        telemetry[rival+"-"+arm] = {k:sum(x[k] for x in group) for k in
            ("timedBeliefMoves","beliefSeconds","beliefOver5","compiledCalls","acceptedMoves","missingTrace")}
        telemetry[rival+"-"+arm]["sources"] = {key:sum(x["sources"].get(key,0) for x in group)
            for key in sorted({k for x in group for k in x["sources"]})}
        telemetry[rival+"-"+arm]["meanFinishBank"] = mean(x["finishBank"] for x in group)
    coverage = all(any(r["compiledCalls"] > 0 and r["color"] == color for r in panels[rival,"compiled"])
                   for color in ("white","black") for rival in p["opponents"])
    advance = coverage and not failures
    interval = None
    if stage == "match":
        rng = random.Random(p["bootstrapSeed"])
        sims = sorted(mean(mean(rng.choices(differences[r], k=len(differences[r]))) for r in p["opponents"])
                      for _ in range(10000))
        interval = [sims[249], sims[9749]]
        advance = bool(advance and total >= .05 and interval[0] > 0 and min(gains.values()) >= 0
                       and gains["v7"] > 0 and points["v7"]["compiled"] > p["pairsPerOpponent"])
    return dict(games=len(rows),points=points,gains=gains,pooledGain=total,paired95=interval,
                forfeits=failures,telemetry=telemetry,coverage=coverage,advance=advance)


def launch(p, spec, focal, seed, log):
    if focal:
        argv = jobs.actor(p,log,seed,ROOT/p["output"]/"brain")
        argv.insert(1,"FOW_COMPILED_VIEW="+("1" if spec["arm"]=="compiled" else "0"))
        return argv
    if spec["opponent"] == "v4":
        return [sys.executable,"-I","-S","-B",str(ROOT/".build"/p["id"]/"launch.py"),
                "--seed",str(seed),"--metrics",str(log)]
    if spec["opponent"] == "auxiliary":
        return command_for(ROOT,p["auxiliarySpec"],{},seed,log)
    assert spec["opponent"] == "v7"
    return jobs.actor(p,log,seed,ROOT/p["frozenExperiment"]/"brain")


def play(p, dest):
    spec = read(dest/"spec.json")
    raw_match = bank.matches.referee.run_match
    original_audit = bank.audit_game
    def match(*args, **kwargs):
        game = raw_match(*args, **kwargs)
        if spec["opponent"] == "auxiliary":
            side = "black" if spec["color"] == "white" else "white"
            log = dest/(side+".jsonl")
            if log.exists():
                raw = log.read_bytes()
                with gzip.open(dest/(side+"-raw.jsonl.gz"), "xb") as backup:
                    backup.write(raw)
                with log.open("w") as f:
                    for line in raw.splitlines():
                        record=json.loads(line)
                        assert type(record["fallback"]) is bool and record["clockAtPrompt"] >= 0
                        assert "bank" not in record and "decisionSource" not in record
                        record.update(bank=record["clockAtPrompt"],
                                      decisionSource="fallback" if record["fallback"] else "search")
                        print(json.dumps(record),file=f)
        return game
    def audit(plan,folder,s,table):
        row = original_audit(plan,folder,s,table)
        side = spec["color"]
        log = folder/(side+".jsonl.gz")
        turns = bank.traces(log) if log.exists() else []
        with gzip.open(folder/"replay.json.gz","rt") as stream:
            frames = json.load(stream)["frames"]
        seat = int(side=="black")
        accepted = len(frames[seat+1::2])
        turns = turns[:accepted]
        enabled = spec["arm"] == "compiled"
        known = [t for t in turns if "beliefSeconds" in t]
        assert all("compiledViewCalls" in t for t in known)
        assert enabled or all(t.get("compiledViewCalls",0) == 0 for t in turns)
        with gzip.open(folder/"isolation.json.gz","rt") as stream:
            events = json.load(stream)
        extra = [e for e in events if "extensionSeconds" in e]
        assert len(extra)==sum("controlError" in e for e in events)
        assert not any(e.get("unresolvedStop") for e in events)
        assert all(all(t["state"] in ("T","t","Z") for t in e["processes"]) for e in extra)
        for key in ("addedSeconds","addedTurns","ordinaryTurns"):
            row.pop(key)
        return dict(row,acceptedMoves=accepted,missingTrace=accepted-len(turns),timedBeliefMoves=len(known),
                    beliefSeconds=sum(t["beliefSeconds"] for t in known),
                    beliefOver5=sum(t["beliefSeconds"]>5 for t in known),
                    compiledCalls=sum(t.get("compiledViewCalls",0) for t in turns),
                    finishBank=frames[-1]["clocks"][seat],extendedStops=len(extra))
    with patch.object(bank.matches.referee,"run_match",match), patch.object(isolation,"PreserveStops",PatientStops), \
         patch.object(bank,"launch_argv",launch), patch.object(bank,"audit_game",audit):
        bank.play(p,dest,{})


def install(p,out):
    source = out/"sources"
    shutil.copytree(ROOT/p["frozenExperiment"]/"sources",source)
    original = source/"belief.cpp"
    assert digest(original)==p["beliefSha256"]
    code = (out/"diagnostic"/"belief.cpp").read_text()
    code = bank.replace(code, "static int compiled_observe(", "static uint64_t compiled_calls=0;\nstatic int compiled_observe(")
    code = bank.replace(code, "CompiledView evidence(view,pool.side);", "++compiled_calls; CompiledView evidence(view,pool.side);")
    original.write_text(code)
    brain = source/"brain.cpp"
    code = bank.replace(brain.read_text(), "                auto started=now();",
                        "                const auto before_calls=compiled_calls;\n                auto started=now();")
    brain.write_text(bank.replace(code,'m.set("beliefSeconds",elapsed);',
                                  'm.set("compiledViewCalls",compiled_calls-before_calls);m.set("beliefSeconds",elapsed);'))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(brain),"-o",str(out/"brain")],check=True)
    misty = ROOT/".build"/p["id"]
    bank.unpack(ROOT/p["mistyArchive"],misty,p["remoteHashes"][p["mistyArchive"]])
    adapter = misty/"benchmarks/misty_deadline_contract/adapter.py"
    updated = bank.replace(adapter.read_text(),"        self.own=chosen\n",
                           '        row["decisionSource"]=row["source"]\n        self.own=chosen\n')
    compile(updated,str(adapter),"exec")
    adapter.write_text(updated)
    return dict(brain=digest(out/"brain"),v4Adapter=digest(adapter),
                sourceHashes={f.name:digest(f) for f in source.iterdir() if f.is_file()})


def run(p,path):
    assert bank.state()==1
    for name,h in (p["hashes"]|p["remoteHashes"]).items():
        assert digest(ROOT/name)==h,name
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json", p)
    mech = read(Path(__file__).with_name("protocol.json"))
    resources = bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes = bank.shared.bounded.LANES = resources["lanes"]
    save(out/"allocation.json",resources)
    affinity = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0,{lanes[0][0]})
        study.diagnose(mech,out/"diagnostic",(ROOT/p["frozenExperiment"]/"sources/belief.cpp").read_bytes())
    finally:
        os.sched_setaffinity(0,affinity)
    diagnostic = read(out/"diagnostic"/"result.json")
    if not diagnostic["qualifies"]:
        save(out/"result.json",dict(stage="private-history speed",status="stopped at diagnostic",scores=diagnostic))
        return
    build = install(p,out)
    save(out/"build.json",build)
    def check(i):
        dest = out/"isolation"/str(i)
        dest.mkdir(parents=True)
        result = bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",dest],dest/"worker",i,timeout=90)
        return result["returncode"]==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        passed=list(pool.map(check,range(len(lanes))))
    save(out/"isolation"/"result.json",dict(passed=passed,cyclesPerLane=40))
    assert all(passed)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    for color in ("white","black"):
        dest = out/"parity"/color
        dest.mkdir(parents=True)
        parity=jobs.probe(p,dest,dict(stage="parity",white=color=="white",seed=p["probeSeed"]))
        log=dest/"on.jsonl"
        argv=launch(p,dict(arm="compiled"),True,p["probeSeed"],log)
        argv[argv.index("--rounds")+1]="8"
        jobs.short_trial(p,dest,argv,color=="white",None,1)
        row=read(log)
        assert row["decisionSource"]=="search" and row["compiledViewCalls"]>0
        assert {k:row[k] for k in parity["parity"][0]}==parity["parity"][0]
        save(dest/"result.json", dict(parity,enabledCalls=row["compiledViewCalls"]))
    for stage in ("safety","match"):
        with patch.object(jobs,"__file__",__file__):
            rows=jobs.execute(p,path,stage,roster(p,stage),lanes)
        result=score(p,rows,stage)
        save(out/(stage+"-summary.json"),result)
        assert digest(out/"brain")==build["brain"]
        if not result["advance"] or stage=="match":
            save(out/"result.json",dict(stage=stage,scores=result))
            break


if __name__ == "__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with study.compute_slot(plan["id"]):
            run(plan,path)
    elif sys.argv[2]=="--lane":
        with patch.object(isolated_bank_study,"ObservedStops",PatientStops):
            isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(plan,Path(sys.argv[2]))
