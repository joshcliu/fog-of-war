"""Matched, independently switched trials of Misty's stability and recapture proposals."""
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from collections import Counter
from statistics import median
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_misty_issues_8_16.build import build
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_streamed_search import matches

ARMS = ("control", "stable", "recapture")

def read(path):
    return json.loads(path.read_bytes())

def play(plan, dest):
    spec = read(dest / "spec.json")

    def issue_command(p, role, seed, logfile):
        arm = spec["arm"] if role == "candidate" else "control"
        return ["env", "FOW_MISTY_ISSUE="+arm, *command(p, role, seed, logfile)]

    with patch.object(matches, "command", issue_command):
        matches.play(plan, dest)
    score = read(dest / "score.json")
    path = dest / (spec["color"]+".jsonl.gz")
    rows = list(map(json.loads, gzip.open(path, "rt"))) if path.exists() else []
    moves = json.load(gzip.open(dest/"replay.json.gz", "rt"))["frames"][1+int(spec["color"]=="black")::2]
    rows = rows[:len(moves)]
    searched = [r for r in rows if r["decisionSource"]=="search"]
    assert all("stabilityStop" in r and "recaptureUpdated" in r for r in searched)
    assert all(not r["stabilityStop"] or spec["arm"]=="stable" for r in searched)
    assert all(not r["recaptureEligible"] or spec["arm"]=="recapture" for r in searched)
    score["telemetry"] = {
        "searched": len(searched), "stops": sum(r["stabilityStop"] for r in searched),
        "releasedSeconds": sum(r["refinementLeft"] for r in searched),
        "eligible": sum(r["recaptureEligible"] for r in searched),
        "rescored": sum(r["recaptureUpdated"] for r in searched),
        "changedTurns": sum(r["recaptureChanges"]>0 for r in searched),
        "timeouts": sum(r["recaptureTimeout"] for r in searched),
        "recaptureSeconds": sum(r["recaptureSeconds"] for r in searched),
    }
    shared.save(dest / "score.json", score)

def summarize(rows, arms, first, count):
    by_seed = {}
    panels = {}
    for arm in arms:
        games = [r for r in rows if r["arm"]==arm]
        assert {(r["seed"],r["color"]) for r in games} == {(s,c) for s in range(first,first+count) for c in ("white","black")}
        assert len(games)==2*count
        by_seed[arm] = [sum(r["points"] for r in games if r["seed"]==s)/2 for s in range(first,first+count)]
        totals = Counter()
        for g in games:
            totals.update(g["telemetry"])
        panels[arm] = dict(points=sum(r["points"] for r in games), games=len(games),
            wdl=[sum(r["points"]==score for r in games) for score in (1,.5,0)],
            forfeits=sum(bool(r["forfeit"]) for r in games), ownForfeits=sum(r["forfeit"]==r["color"] for r in games),
            score=interval(by_seed[arm]), telemetry=dict(totals),
            activeGames=sum(bool(r["telemetry"]["stops"] or r["telemetry"]["changedTurns"]) for r in games))
    if "control" in arms:
        for arm in arms:
            panels[arm]["differenceToControl"] = interval([a-b for a,b in zip(by_seed[arm],by_seed["control"],strict=True)])
    return panels

def run(plan, protocol):
    assert state()==1
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=pin: raise ValueError("Input mismatch: "+name)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol,out/"protocol.json")
    binary, contract=build(ROOT/plan["base"],out)
    receipt=subprocess.run([contract,ROOT/plan["stockfish"]],check=True,capture_output=True,text=True)
    shared.save(out/"contract.json",json.loads(receipt.stdout))
    os.environ["FOW_MISTY_ISSUE"]="control"
    shared.save(out/"parity.json",check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    shared.save(out/"build.json",dict(binary=shared.sha(binary),sources={p.name:shared.sha(p) for p in (out/"sources").iterdir()}))
    allocation=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    (out/"slots").mkdir()
    for n in range(6):(out/"slots"/str(n)).touch()

    def worker(spec, lane):
        dest=out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,protocol,dest],dest/"worker",lane,timeout=3600)
        if rec["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-2000:])
        return dict(ok=True,row=read(dest/"score.json"))

    arms=list(ARMS)
    for stage,count,first in (("safety",4,plan["safetySeed"]),("match",25,plan["firstSeed"])):
        roster=fixtures(dict(plan,arms=arms,pairs=count,firstSeed=first))
        for spec in roster:spec.update(stage=stage,workers=0)
        random.Random(first).shuffle(roster)
        shared.save(out/(stage+"-fixtures.json"),roster)
        def publish(item):
            with (out/(stage+"-closed.jsonl")).open("a") as f:print(json.dumps(item),file=f)
        finished=shared.schedule(roster,lanes,worker,publish)
        if len(finished)!=len(roster) or not all(r["ok"] for r in finished): raise RuntimeError("Incomplete schedule")
        panels=summarize([r["row"] for r in finished],arms,first,count)
        shared.save(out/(stage+"-summary.json"),panels)
        if stage=="safety":
            if panels["control"]["forfeits"]:raise RuntimeError("Control safety forfeit")
            arms=[a for a in arms if not panels[a]["forfeits"]]
            if len(arms)==1:return
        assert shared.sha(binary)==read(out/"build.json")["binary"]
        assert all(shared.sha(ROOT/path)==pin for path,pin in plan["remoteHashes"].items())

if __name__=="__main__":
    protocol=Path(sys.argv[1]).resolve()
    plan=read(protocol)
    if len(sys.argv)==3:play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):run(plan,protocol)
