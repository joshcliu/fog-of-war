"""Qualify a learned root prior and run a matched 50-game panel with its control."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_learned_root_prior.build import build
from benchmarks.v6_learned_root_prior.qualification import compare, environment
from benchmarks.v6_streamed_search import matches


def read(path):
    return json.loads(path.read_bytes())


def play(plan, dest):
    spec = read(dest/"spec.json")
    paths = dict(model=ROOT/plan["model"], python=ROOT/plan["modelPython"])
    def seated(p, role, seed, logfile):
        enabled = role=="candidate" and spec["arm"]=="learned"
        env = environment(**paths, enabled=enabled)
        return ["env", *(k+"="+v for k,v in env.items()), *command(p, role, seed, logfile)]
    with patch.object(matches, "command", seated):
        matches.play(plan,dest)
    score = read(dest/"score.json")
    receipt = read(dest/"receipt.json")
    game = json.loads(gzip.decompress((dest/"replay.json.gz").read_bytes()))
    score["opening"] = [r["move"] for r in game["frames"][1:9]]
    for color, argv in zip(("white","black"),receipt["commands"],strict=True):
        candidate = color==spec["color"]
        assert Path(argv[argv.index("--brain")+1]) == ROOT/(plan["output"]+"/brain" if candidate else plan["reserveBrain"])
        assert int(argv[argv.index("--seed")+1]) == spec[color+"Seed"]
        assert argv[argv.index("--rounds")+1]=="0"
        assert f"FOW_PLACEMENT_PRIOR={int(candidate and spec['arm']=='learned')}" in argv
    path=dest/(spec["color"]+".jsonl.gz")
    records=list(map(json.loads,gzip.open(path,"rt"))) if path.exists() else []
    rows=[r for r in records if r["decisionSource"]=="search"]
    enabled=spec["arm"]=="learned"
    assert all(r["priorEnabled"]==enabled for r in rows)
    assert all(0<=r["priorScored"]<=256 and 0<=r["priorTV"]<=.5+1e-8 for r in rows)
    score["prior"]=dict(searched=len(rows),active=sum(r["priorTV"]>1e-9 for r in rows),
                        expired=sum(r["priorExpired"] for r in rows),
                        invalid=sum(r["priorInvalid"] for r in rows),
                        transport=sum(r["priorTransport"] for r in rows),
                        seconds=sum(r["priorSeconds"] for r in rows))
    shared.save(dest/"score.json",score)


def run_stage(plan, protocol, stage, lanes):
    out=ROOT/plan["output"]
    safety=stage=="safety"
    count,first=(4,plan["safetySeed"]) if safety else (25,plan["firstSeed"])
    arms=["control","learned"]
    roster=fixtures(dict(plan,arms=arms,pairs=count,firstSeed=first))
    for spec in roster: spec.update(stage=stage,workers=0)
    random.Random(first).shuffle(roster)
    shared.save(out/(stage+"-fixtures.json"),roster)
    def worker(spec,lane):
        dest=out/stage/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,protocol,dest],dest/"worker",lane,timeout=3600)
        if rec["returncode"]: raise RuntimeError((dest/"worker/stderr.txt").read_text()[-2000:])
        return dict(ok=True,row=read(dest/"score.json"))
    def closed(receipt):
        with (out/(stage+"-closed.jsonl")).open("a") as f: print(json.dumps(receipt),file=f)
    finished=shared.schedule(roster,lanes,worker,closed)
    assert len(finished)==len(roster) and all(r["ok"] for r in finished)
    rates,panels={},{}
    for arm in arms:
        games=[r["row"] for r in finished if r["row"]["arm"]==arm]
        assert len(games)==2*count
        assert {(g["color"],g["seed"]) for g in games}=={(c,s) for s in range(first,first+count) for c in ("white","black")}
        totals=Counter()
        for g in games: totals.update(g["prior"])
        rates[arm]=[sum(g["points"] for g in games if g["seed"]==s)/2 for s in range(first,first+count)]
        panels[arm]=dict(points=sum(g["points"] for g in games),games=len(games),
                         wdl=[sum(g["points"]==v for g in games) for v in (1,.5,0)],
                         forfeits=sum(bool(g["forfeit"]) for g in games),prior=dict(totals),
                         activeGames=sum(g["prior"]["active"]>0 for g in games),
                         openings=len({tuple(g["opening"]) for g in games}),interval=interval(rates[arm]))
    shared.save(out/(stage+"-summary.json"),dict(arms=panels, difference=interval(
        [a-b for a,b in zip(rates["learned"],rates["control"],strict=True)])))
    return panels


def run(plan,protocol):
    if state()!=1: raise RuntimeError("unexpected THP state")
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=pin: raise ValueError("Input mismatch: "+name)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol,out/"protocol.json")
    binary=build(ROOT/plan["base"],out)
    engine=ROOT/plan["stockfish"]
    contract=out/"contract"
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I"+str(out/"sources"),
                    Path(__file__).with_name("contract.cpp"),"-o",contract],check=True)
    shared.save(out/"mass-contract.json",json.loads(subprocess.check_output([contract])))
    shared.save(out/"build.json",dict(binary=shared.sha(binary),sources={p.name:shared.sha(p) for p in (out/"sources").iterdir()}))
    with patch.dict(os.environ,{"FOW_PLACEMENT_PRIOR":"0"}):
        shared.save(out/"parity.json",check_parity(binary,ROOT/plan["reserveBrain"],engine))
    checks=compare(plan["cases"],binary,engine,ROOT/plan["model"],ROOT/plan["modelPython"])
    shared.save(out/"private-replays.json",checks)
    fresh=[c for c in checks if c["case"]["kind"]=="held-out"]
    eligible=(sum(c["turns"][-1]["prior"]["priorTV"]>1e-9 for c in fresh)>=2 and
              any(c["turns"][-1]["policyTV"]>1e-6 for c in fresh))
    shared.save(out/"replay-gate.json",dict(qualified=eligible))
    if not eligible:return
    alloc=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for n in range(6): (out/"slots"/str(n)).touch()
    for stage in ("safety","match"):
        panels=run_stage(plan,protocol,stage,alloc["lanes"])
        assert shared.sha(binary)==read(out/"build.json")["binary"]
        assert all(shared.sha(ROOT/path)==pin for path,pin in plan["remoteHashes"].items())
        learned=panels["learned"]
        clean=not (learned["prior"]["invalid"] or learned["prior"]["transport"] or any(p["forfeits"] for p in panels.values()))
        passed=bool(clean and learned["activeGames"] and (stage=="safety" or learned["points"]>=37.5))
        shared.save(out/(stage+"-gate.json"),dict(qualified=passed))
        if not passed:return


if __name__=="__main__":
    protocol=Path(sys.argv[1]).resolve()
    plan=read(protocol)
    if len(sys.argv)==3:play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):run(plan,protocol)

