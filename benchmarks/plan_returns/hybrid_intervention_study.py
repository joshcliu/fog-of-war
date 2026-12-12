"""Measure the downstream value of competing first moves under a common guided continuation."""
from collections import defaultdict
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np

from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.correction_returns.branch import ResolveActor, qualify_resolve
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.plan_returns.hybrid_intervention_worker import command
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read, save
from referee import Bot, FowBoard, observation


def check_hybrid_history(directory):
    """Compare the private history used for every live hybrid decision with the actual wire."""
    calls = viewrpc(directory)
    next(calls)
    restore, _ = next(calls)
    views = list(restore["observations"])
    own = dict(restore["ownMoves"])
    decisions = 0
    for query, reply in calls:
        op = query["op"]
        if op == "observe":
            views.append(query["observation"])
        elif op == "force":
            own[str(len(views)-1)] = query["move"]
        elif op == "play":
            row = reply["row"]
            assert reply["ply"] == len(views)-1
            assert row["guidedHistorySha256"] == digest(dict(observations=views, ownMoves=own))
            assert row["learnedWorldSearch"]["totalBudget"] == row["budgetSeconds"]
            own[str(reply["ply"])] = reply["move"]
            decisions += 1
        else:
            assert op == "close"
    return decisions


def qualify_guided(plan, folder, startup):
    """Check the ordinary player and restored player at the same opening, before branch games."""
    seed = 206119701
    view = observation(FowBoard(), True)
    public = command(plan, seed, folder/"ordinary.jsonl")
    public[4] = str(ROOT/"benchmarks/plan_returns/world_search_actor.py")
    bot = Bot(public, True, 180., 2.)
    try:
        bot.observe(view, 0)
        ordinary, _ = bot.move(180.)
    finally:
        bot.close()
    actor = ResolveActor(command(plan,seed,folder/"guided.jsonl"),"white",folder/"guided",startup)
    inputs = dict(observations=[view],ownMoves={})
    try:
        state = actor.call(dict(op="restore",seconds=120.,**inputs),125.)
        assert state["complete"] and state["transcriptSha256"]==digest(inputs)
        live = actor.call(dict(op="play",clock=180.,increment=2.,iterations=None),9.)
    finally:
        actor.close()
    native = json.loads((folder/"ordinary.jsonl").read_text().splitlines()[-1])
    restored = live["row"]
    assert native["move"]==ordinary and ordinary in live["legal"] and restored["guidedHistorySha256"]==digest(inputs)
    for key in ("digest", "endpoint", "currentWorlds", "ply", "source"):
        assert native[key]==restored[key], key
    assert live["move"] in live["legal"]
    if native["source"]=="book":
        assert live["move"]==ordinary
    save(folder/"guided-parity.json",dict(ordinary=ordinary,restored=live["move"],source=native["source"],
                                         privateDigest=digest(inputs),legal=live["legal"]))


def summarize(plan, output):
    grouped = defaultdict(dict)
    for job in plan["jobs"]:
        case = plan["cases"][str(job["parent"])]
        result = read(output / f"branch-{job['index']:04d}/result.json")
        assert result["status"] == "complete" and result["job"] == job
        key = job["parent"], job["repeat"]
        assert job["action"] not in grouped[key]
        points = { "1-0": float(case["side"]=="white"), "0-1": float(case["side"]=="black"), "1/2-1/2": .5 }
        grouped[key][job["action"]] = points[result["result"]], result["receipt"]
    measurements = []
    for (i, repeat), arms in sorted(grouped.items()):
        native, native_receipt = arms[0]
        hybrid, hybrid_receipt = arms[1]
        assert native_receipt == hybrid_receipt
        case = plan["cases"][str(i)]
        measurements.append(dict(origin=i, family=case["originSeed"], defender=case["opponent"],
                                 repeat=repeat, native=native, hybrid=hybrid, delta=hybrid-native))
    assert len(measurements) == 2*len(plan["cases"])
    save(output/"matched-returns.json", measurements)
    scores = {}
    for defender in ("release", "misty-resolve"):
        pairs = [m for m in measurements if m["defender"]==defender]
        families = sorted({m["family"] for m in pairs})
        totals = np.array([[sum(m["delta"] for m in pairs if m["family"]==f),
                            sum(m["family"]==f for m in pairs)] for f in families])
        draws = np.random.default_rng(plan["bootstrapSeed"]).integers(len(families),size=(10000,len(families)))
        sums = totals[draws].sum(1)
        scores[defender] = dict(pairs=len(pairs), families=len(families), nativePoints=sum(m["native"] for m in pairs),
                                hybridPoints=sum(m["hybrid"] for m in pairs), paired95=np.quantile(sums[:,0]/sums[:,1],[.025,.975]).tolist())
    return dict(branches=len(plan["jobs"]), origins=len(plan["cases"]), scores=scores,
                passedForfeits=0, developmentOnly=True)


def study(path):
    plan = read(path)
    output = ROOT/plan["output"]
    with compute_slot(plan["id"]) as fd:
        output.mkdir(exist_ok=False)
        save(output/"protocol.json",plan)
        expected = {**pins(plan), **roster_pins(plan)}
        verify(expected)
        save(output/"pins.json",expected)
        resources = hardware(plan)
        save(output/"hardware.json",resources)
        execution.LANES = resources["lanes"]
        startup = output/"startup-slots"
        startup.mkdir()
        for number in range(2):
            (startup/str(number)).touch()
        parity = output/"parity"
        parity.mkdir()

        def run(index,lane):
            job = plan["jobs"][index]
            folder = output/f"branch-{index:04d}"
            folder.mkdir(exist_ok=False)
            cmd = [ROOT/plan["python"],"-B",ROOT/"benchmarks/plan_returns/hybrid_intervention_worker.py",path,str(index)]
            proc = execution.run_logged(cmd,folder/"execution",lane,timeout=plan["branchWallSeconds"],slot_fd=fd)
            if proc["returncode"]:
                return dict(index=index, ok=False, code=proc["returncode"])
            wire_check(plan,output,job)
            side = plan["cases"][str(job["parent"])]["side"]
            count = check_hybrid_history(folder/side)
            return dict(index=index, ok=True, guidedDecisions=count)

        def record(row):
            with (output/"progress.jsonl").open("a") as stream:
                stream.write(json.dumps(row)+"\n")
        try:
            old = os.sched_getaffinity(0)
            try:
                os.sched_setaffinity(0,resources["lanes"][0])
                qualify_resolve(plan,parity,startup)
                qualify_guided(plan,parity,startup)
            finally:
                os.sched_setaffinity(0,old)
            for indices in (list(range(4)), list(range(4,len(plan["jobs"])))):
                finished = schedule(indices,resources["lanes"][:len(indices)],run,record)
                assert len(finished)==len(indices) and all(row["ok"] for row in finished), finished
                if indices[0]==0:
                    assert sum(row["guidedDecisions"] for row in finished)>0
                    for left, right in ((0,1),(2,3)):
                        assert plan["jobs"][left]["parent"]==plan["jobs"][right]["parent"]
                        outcomes = [read(output/f"branch-{i:04d}/result.json") for i in (left,right)]
                        assert outcomes[0]["receipt"]==outcomes[1]["receipt"]
                    save(output/"pilots.json",finished)
            results = summarize(plan,output)
            verify(expected)
            save(output/"review.json",results)
        except BaseException as error:
            save(output/"failure.json",dict(error=repr(error)))
            raise


if __name__=="__main__":
    study(Path(sys.argv[1]).resolve())
