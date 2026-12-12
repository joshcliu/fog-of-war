"""Generate native terminal returns, fit a private selector, and evaluate on other openings."""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position, qualify_resolve
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.plan_returns.selector import choose, fit
from benchmarks.submission_composition.study import read, save, sha
from referee import fow_moves, outcome, position_key


def audit(p, job, folder):
    c = p["cases"][str(job["parent"])]
    result = read(folder/"result.json")
    assert result["status"] == "complete" and result["job"] == job
    board, reps, clocks, _ = position(p,c)
    logs = [json.loads(s) for s in (folder/"moves.jsonl").read_text().splitlines()]
    assert len(logs) == result["plies"] and logs
    assert (logs[0]["move"],logs[0]["elapsed"]) == (c["actions"][job["action"]], c["rootSeconds"])
    notes = {}
    for side in ("white","black"):
        assert read(folder/side/"exit.json")["returncode"] == 0
        for line in (folder/side/"private-rpc.jsonl").open():
            packet = json.loads(line)
            if packet["direction"] != "output" or "row" not in packet["value"]:
                continue
            response = packet["value"]
            row = response["row"]
            ply = row["ply"]
            assert side == ("white","black")[ply%2]
            assert response["move"] == row["move"] == logs[ply-c["ply"]]["move"]
            opportunity = (side == c["side"] and job["option"] >= 0 and ply-c["ply"] in (2,4,6,8))
            assert ("planReturn" in row) == opportunity
            if opportunity:
                n = row["planReturn"]
                assert n["option"]==job["option"] and n["original"] in response["legal"]
                assert set(n["candidates"]) <= set(response["legal"])
                assert row["move"] == (n["proposed"] if n["applied"] else n["original"])
                assert n["applied"] == (row["move"] != n["original"])
                notes[ply] = n
    for e in logs:
        seat = int(not board.turn)
        assert outcome(board,reps) is None and e["move"] in {m.uci() for m in fow_moves(board)}
        assert 0 <= e["elapsed"] < clocks[seat]
        clocks[seat] += 2. - e["elapsed"]
        assert all(abs(x-y)<1e-6 for x,y in zip(clocks,e["clocks"],strict=True))
        board.push_uci(e["move"])
        reps[position_key(board)]+=1
    assert tuple(outcome(board,reps)) == (result["result"], result["reason"])
    assert clocks == result["clocks"]
    points = .5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==(c["side"]=="white"))
    return dict(job=job,points=points,receipt=result["receipt"],plies=len(logs),reason=result["reason"],
                opportunities=len(notes),changes=sum(n["applied"] for n in notes.values()),
                reasons=dict(Counter(n["reason"] for n in notes.values())))


def study(p,path):
    out = ROOT/p["output"]
    with compute_slot(p["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        artifacts = pins(p)
        artifacts.update(roster_pins(p))
        verify(artifacts)
        save(out/"pins.json",artifacts)
        hw = hardware(p)
        save(out/"hardware.json",hw)
        execution.LANES = hw["lanes"]
        slots = out/"startup-slots"
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch(exist_ok=False)
        parity = out/"parity"
        parity.mkdir()
        affinity = os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0])
            qualify_resolve(p,parity,slots)
        finally:
            os.sched_setaffinity(0,affinity)

        def play(job, lane):
            folder = out/f"branch-{job['index']:04d}"
            folder.mkdir(exist_ok=False)
            save(folder/"job.json",job)
            rec = execution.run_logged([ROOT/p["python"],"-B",ROOT/"benchmarks/plan_returns/worker.py",
                                        path,folder/"job.json"],folder/"execution",lane,
                                       timeout=p["branchWallSeconds"],slot_fd=fd)
            assert rec["returncode"]==0, f"branch {job['index']} exited {rec['returncode']}"
            evidence = audit(p,job,folder)
            save(folder/"audit.json",evidence)
            return dict(index=job["index"],parent=job["parent"],ok=True,
                        points=evidence["points"],changes=evidence["changes"])

        def publish(row):
            with (out/"progress.jsonl").open("a") as f:
                f.write(json.dumps(row)+"\n")

        def batch(jobs):
            rows = schedule(jobs,hw["lanes"],play,publish)
            assert len(rows)==len(jobs) and all(r["ok"] for r in rows), "See counted failures in progress.jsonl"

        train = p["trainJobs"]
        # This is an actual assigned intervention and is counted once in training.
        first = next(j for j in train if j["option"]>=0)
        batch([first])
        jobs = [j for j in train if j!=first]
        random.Random(168013).shuffle(jobs)
        batch(jobs)
        def evidence(j):
            return read(out/f"branch-{j['index']:04d}"/"audit.json")
        controls = {j["parent"]:evidence(j) for j in train if j["option"]<0}
        examples = []
        changes = 0
        for j in train:
            if j["option"]<0:
                continue
            e = evidence(j)
            base = controls[j["parent"]]
            assert e["receipt"] == base["receipt"] and j["seed"]==base["job"]["seed"]
            changes+=e["changes"]
            c = p["cases"][str(j["parent"])]
            examples.append(dict(parent=j["parent"],option=j["option"],points=e["points"],
                                 features=c["features"][j["option"]],gain=e["points"]-base["points"]))
        verify(artifacts)
        save(out/"training-returns.json",dict(examples=examples,actualChanges=changes))
        if not changes:
            save(out/"review.json",dict(passed=False,reason="no executed alternatives",trainingGames=len(train)))
            return
        model = fit(examples)
        save(out/"selector.json",model)
        val, assignments = [], []
        for c in p["cases"].values():
            if c["split"]!="validation":
                continue
            option, estimates = choose(model,c)
            for oi,opp in enumerate(p["opponents"]):
                shared = {}
                arms = {}
                for root in ("native","learned"):
                    for follow in ("native","learned"):
                        move = c["native"] if root=="native" or option<0 else c["rootByOption"][option]
                        action = c["actions"].index(move)
                        plan = -1 if follow=="native" else option
                        key = action, plan
                        if key not in shared:
                            job = dict(index=len(train)+len(val),parent=c["index"],option=plan,action=action,
                                       opponent=opp,seed=168020100+4*c["index"]+2*oi)
                            val.append(job)
                            shared[key] = job["index"]
                        arms[root+"-"+follow] = shared[key]
                assignments.append(dict(parent=c["index"],opponent=opp,option=option,gains=estimates,arms=arms))
        save(out/"sealed-validation.json",dict(modelSha256=sha(out/"selector.json"),jobs=val,assignments=assignments))
        random.Random(168014).shuffle(val)
        batch(val)
        audited = {j["index"]:evidence(j) for j in val}
        reports = {}
        passed = True
        for opponent in p["opponents"]:
            totals = Counter()
            full, follow = [], []
            for assign in assignments:
                if assign["opponent"]!=opponent:
                    continue
                rows = {k:audited[i] for k,i in assign["arms"].items()}
                assert all(q["receipt"]==rows["native-native"]["receipt"] for q in rows.values())
                points = {k:q["points"] for k,q in rows.items()}
                totals.update(points)
                full.append(points["learned-learned"]-points["native-native"])
                follow.append(points["native-learned"]-points["native-native"])
            rng = random.Random(168015)
            boot=sorted(sum(rng.choices(full,k=len(full)))/len(full) for _ in range(10000))
            reports[opponent]=dict(points=dict(totals),denominator=len(full),fullGain=sum(full)/len(full),
                                   fullPaired95=[boot[249],boot[9749]],followThroughGain=sum(follow)/len(follow))
            passed &= boot[249]>0 and sum(follow)>0
        verify(artifacts)
        save(out/"review.json",dict(trainingGames=len(train),validationGames=len(val),validation=reports,
                                    validationChanges=sum(e["changes"] for e in audited.values()),passed=passed))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    args=parser.parse_args()
    study(read(args.plan),args.plan.resolve())
