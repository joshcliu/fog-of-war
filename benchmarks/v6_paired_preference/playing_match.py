"""Confirm the frozen paired-return selector on fresh games after prospective qualification."""
from collections import Counter
import json
import math
import os
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import read, write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_paired_preference import model, playing_build, playing_contract, study
from benchmarks.v6_phase_clock import contracts, matrix, replication

SIDES = ("white", "black")


def admission(parent, expected_plan):
    if shared.sha(parent/"protocol.json") != shared.sha(expected_plan):
        raise ValueError("training protocol mismatch")
    summary = read(parent/"summary.json")
    if summary.get("qualifies") is not True:
        raise ValueError("terminal-outcome learner did not qualify")
    thresholds_ok = (summary["fitOpenings"] >= 40 and summary["heldOutOpenings"] >= 20
                     and summary["sameMoveOrigins"] >= 6 and summary["signFlipP"] >= .05
                     and summary["changedOpenings"] >= 8 and summary["meanGain"] >= .04
                     and summary["oneSided95Lower"] > 0 and summary["cleanGain"] > 0)
    if not thresholds_ok or not read(parent/"qualification.json")["passed"]:
        raise ValueError("inconsistent prospective qualification")
    plan = read(expected_plan)
    roster = {s["id"]: s for s in plan["qualification"] + plan["slots"]}
    rows = [json.loads(line) for line in (parent/"closed.jsonl").read_text().splitlines()]
    if len(roster) != 204 or len(rows) != len(roster) or {r["spec"]["id"] for r in rows} != roster.keys():
        raise ValueError("incomplete or duplicate training slots")
    for row in rows:
        if not row["ok"] or row["spec"] != roster[row["spec"]["id"]]:
            raise ValueError("invalid training receipt")
    fitted = read(parent/"locked-model.json")
    sealed = read(parent/"sealed-choices.json")
    graded = {r["id"]:r for r in read(parent/"graded-choices.json")}
    held_out = {r["spec"]["id"]:r for r in rows if r["enrolled"] and r["spec"]["stage"] == "pilot"
                and study.fold(r["opening"]) == 0}
    if len(sealed) != len(held_out) or {r["id"] for r in sealed} != held_out.keys() or graded.keys() != held_out.keys():
        raise ValueError("held-out roster mismatch")
    for receipt in sealed:
        row = held_out[receipt["id"]]
        pred = model.predict(fitted, row["x"])
        graded_row = graded[receipt["id"]]
        if (receipt["key"] != row["opening"] or not math.isclose(pred, receipt["prediction"], abs_tol=1e-12)
                or any(graded_row[k] != v for k,v in receipt.items())
                or graded_row["switch"] != (pred > fitted["threshold"])):
            raise ValueError("held-out decision disagrees with frozen weights")
    return {name:shared.sha(parent/name) for name in
            ("protocol.json","closed.jsonl","summary.json","locked-model.json","sealed-choices.json","graded-choices.json")}


def fixtures(plan, stage):
    config = plan if stage == "match" else dict(plan, firstSeed=plan["safetySeed"], pairs=2)
    games = replication.fixtures(config)
    for game in games:
        game["stage"] = stage
    random.Random(config["firstSeed"]).shuffle(games)
    return games


def trace_review(rows, moves, failed, enabled, seed, seat):
    n = len(moves)
    assert n - 1 <= len(rows) <= n + int(failed)
    assert [r["move"] for r in rows[:n]] == moves[:len(rows)]
    start = (10, 24, 40)[seed % 3] + seat
    offers = []
    for i, row in enumerate(rows[:n]):
        if "preferencePrediction" not in row:
            continue
        assert enabled and row["decision"] == i+1 and start <= 2*i+seat <= start+5
        assert row["decisionSource"] == "search"
        native, alt = row["preferenceNative"], row["pairAlternative"]
        predicted = row["preferencePrediction"]
        assert native != alt and math.isfinite(predicted)
        assert moves[i] == (alt if predicted > .05 else native)
        assert 0 <= row["preferenceSeconds"] <= row["replySeconds"]
        offers.append(dict(decision=i+1, native=native, alternate=alt, chosen=moves[i],
                           predicted=predicted, seconds=row["preferenceSeconds"], changed=native!=moves[i]))
    assert len(offers) <= 1
    for i, row in enumerate(rows[:n]):
        if i and "preferencePrediction" in rows[i-1] and row["decisionSource"] == "search":
            assert row.get("preferenceFeedback") == moves[i-1]
        if "preferenceFeedback" in row:
            assert enabled and i > 0 and row["preferenceFeedback"] == moves[i-1]
        if not enabled:
            assert not any(k.startswith("preference") or k.startswith("pair") for k in row)
    return dict(offers=offers, sources=dict(Counter(r["decisionSource"] for r in rows[:n])),
                unloggedFinal=max(0,n-len(rows)), feedback=sum("preferenceFeedback" in r for r in rows[:n]),
                skips=dict(Counter(r["preferenceSkip"] for r in rows[:n] if "preferenceSkip" in r)))


def play(plan, dest):
    spec = read(dest/"spec.json")
    focal = SIDES.index(spec["color"])
    out = ROOT/plan["output"]
    clock = plan["safetyClock"] if spec["stage"] == "safety" else plan["clock"]
    commands = []
    for i, side in enumerate(SIDES):
        args = command(plan, spec["arm"] if i == focal else "reserve", spec[side+"Seed"], dest/(side+".jsonl"))
        env = ["env", "-u", "FOW_PREFERENCE_MODEL"]
        if i == focal and spec["arm"] == "selector":
            env.append("FOW_PREFERENCE_MODEL="+str(out/"qualified.txt"))
        commands.append(env + args)
    shared.save(dest/"receipt.json", dict(commands=commands, clock=clock))
    events = []
    names = ["submitted-v6", "submitted-v6"]
    names[focal] = spec["arm"]
    with (patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),
          patch.object(turn_isolation,"GroupControl",isolation.PreserveStops)):
        actor = shared.limited_bot(shared.isolated_bot(referee.Bot,events),out/"slots",6,dest/"startup.jsonl")
        with patch.object(referee, "Bot", actor):
            game = referee.run_match(*commands, base=clock[0], increment=clock[1], match_id=spec["id"],
                                     white_name=names[0], black_name=names[1])
    write_gz(dest/"replay.json.gz", game)
    write_gz(dest/"isolation.json.gz", events)
    audit_replay(game, clock)
    seats = {}
    for i, side in enumerate(SIDES):
        path = dest/(side+".jsonl")
        rows = [json.loads(s) for s in path.read_bytes().splitlines()] if path.exists() else []
        moves = [f["move"] for f in game["frames"][i+1::2]]
        seats[side] = trace_review(rows, moves, game.get("failedSide")==side, i==focal and spec["arm"]=="selector",
                                   spec[side+"Seed"], i)
        if path.exists():
            shared.compress(path)
    points = {"1-0":float(focal==0), "0-1":float(focal==1), "1/2-1/2":.5}[game["result"]]
    shared.save(dest/"score.json", dict(**spec, ok=True, points=points, failedSide=game.get("failedSide"),
                                       reason=game["reason"], seats=seats, plies=len(game["frames"])-1))


def summarize(plan, stage, rows):
    expected = {s["id"]:s for s in fixtures(plan,stage)}
    assert len(rows) == len(expected) and {r["id"] for r in rows} == expected.keys()
    for row in rows:
        assert row["ok"] and all(row[k] == v for k,v in expected[row["id"]].items())
        assert row["points"] in (0,.5,1)
    panels, paired = {}, {}
    for arm in plan["arms"]:
        games = [r for r in rows if r["arm"] == arm]
        paired[arm] = [sum(r["points"] for r in games if r["seed"]==s)/2 for s in sorted({r["seed"] for r in games})]
        offers = [o for r in games for o in r["seats"][r["color"]]["offers"]]
        panels[arm] = dict(games=len(games), points=sum(r["points"] for r in games),
                           wdl=[sum(r["points"] == x for r in games) for x in (1,.5,0)],
                           byColor={s:sum(r["points"] for r in games if r["color"]==s) for s in SIDES},
                           offers=len(offers), switches=sum(o["changed"] for o in offers),
                           forfeits=sum(bool(r["failedSide"]) for r in games),
                           ownForfeits=sum(r["failedSide"]==r["color"] for r in games),
                           unloggedFinal=sum(s["unloggedFinal"] for r in games for s in r["seats"].values()),
                           score=matrix.interval(paired[arm]))
    gain = matrix.interval([a-b for a,b in zip(paired["selector"],paired["control"],strict=True)])
    candidate = panels["selector"]
    return dict(arms=panels, pairedGain=gain, targetMet=(stage=="match" and candidate["games"]==50
                and candidate["points"]>=37.5 and candidate["switches"]>0 and not any(a["forfeits"] for a in panels.values())))


def run(plan, path):
    if state() != 1:
        raise RuntimeError("Use THP-off launcher")
    for name, pin in (plan["remoteHashes"] | plan["hashes"]).items():
        if shared.sha(ROOT/name) != pin:
            raise ValueError("Changed input: "+name)
    parent = ROOT/plan["trainingOutput"]
    evidence = admission(parent, ROOT/plan["trainingPlan"])
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out/"protocol.json")
    playing_build.export_qualified(parent, out/"qualified.txt")
    playing_build.build(out)
    engine, frozen = ROOT/plan["stockfish"], ROOT/plan["reserveBrain"]
    with patch.dict(os.environ, {"FOW_PREFERENCE_MODEL":""}):
        parity = contracts.check_parity(out/"brain", frozen, engine)
    transport = playing_contract.transport(out)
    files = [out/"qualified.txt",out/"brain",frozen,engine]
    identities = {str(p.relative_to(ROOT)):shared.sha(p) for p in files}
    shared.save(out/"qualification.json", dict(parent=evidence, binariesAndModel=identities, parity=parity, transport=transport))
    allocation = shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes = shared.bounded.LANES = allocation["lanes"]
    shared.save(out/"allocation.json", allocation)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()

    def worker(spec, lane):
        dest = out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True, exist_ok=False)
        shared.save(dest/"spec.json",spec)
        receipt = shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=3600)
        if receipt["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1500:])
        return read(dest/"score.json")

    def publish(row):
        with (out/"closed.jsonl").open("a") as stream:
            print(json.dumps(row),file=stream)

    for stage in ("safety","match"):
        games = fixtures(plan, stage)
        shared.save(out/(stage+"-fixtures.json"),games)
        rows = shared.schedule(games,lanes,worker,publish)
        report = summarize(plan,stage,rows)
        shared.save(out/(stage+"-summary.json"),report)
        if any(shared.sha(ROOT/name) != pin for name,pin in identities.items()):
            raise ValueError("Artifact changed during play")
        if any("startup" in r["reason"].lower() for r in rows):
            raise RuntimeError("Startup failure")
        if stage == "safety" and (any(r["failedSide"] for r in rows) or report["arms"]["selector"]["offers"]==0):
            raise RuntimeError("Safety or live inference gate failed")


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = read(path)
    if len(sys.argv) == 3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(plan,path)
