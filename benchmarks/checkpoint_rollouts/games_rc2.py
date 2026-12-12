"""Play the exact two Linux archives and frozen roster bots under the arena clocks."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.checkpoint_rollouts.rc2 import build, CONFIG, OUTPUT
from benchmarks.checkpoint_rollouts.build import PARENT
from benchmarks.checkpoint_rollouts.controller import challenger as native_challenger
from benchmarks.checkpoint_rollouts.safety_floor import clean_challenger
challenger = clean_challenger(native_challenger)
from benchmarks.submission_composition.study import read, save, sha, unpack


def decision_auditor(original, config):
    def audit(row, observation, side):
        trace = row.get("rolloutChoice")
        if not trace:
            return original(row, observation, side)
        proposal = dict(row, move=trace["original"])
        original(proposal, observation, side)
        assert row["ply"] >= config["firstPly"] and row["budgetSeconds"] >= config["minimumTurnBudgetSeconds"]
        assert trace["alternative"] == challenger(proposal, config)
        assert len(trace["pairs"]) <= min(config["worlds"], len(set(row["roots"])))
        for pair in trace["pairs"]:
            assert len(pair) == 2 and all(0 <= low <= high <= 1 for low, high in pair)
        if trace["applied"]:
            assert row["move"] != proposal["move"] and row["move"] == trace["alternative"]
            assert len(trace["pairs"]) >= config["minPairs"]
            gains = [alt[0]-base[1] for base, alt in trace["pairs"]]
            assert sum(gains)/len(gains) >= config["minimumMeanLowerGain"]
        else:
            assert row["move"] == proposal["move"]
    return audit


def play(p, index):
    import referee
    from benchmarks.continual_search.startup_admission import limited_bot
    from benchmarks.misty_goal_roster.match import closed_audit
    from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
    from benchmarks.misty_validation.contracts import command_for
    from benchmarks.misty_v1_opponents import match as legacy
    item = p["games"][index]
    base = ROOT/p["output"]
    out = base/item["id"]/"game"
    out.mkdir()
    clock, seed = p["clocks"][item["stage"]], item["seed"]
    roster = read(ROOT/p["rosterPlan"])
    def archived(folder, seat_seed, name):
        return [str(ROOT/p["python"]), "-I", "-S", "-B", str(base/folder/"launch.py"),
                "--seed", str(seat_seed), "--metrics", str(out/(name+".jsonl"))]
    candidate = archived("candidate", seed, "candidate")
    parent_spec = roster["bots"]["candidate"]
    if item["opponent"] == "release":
        opponent = archived("release", seed + 1000000, "opponent")
        spec = parent_spec
    else:
        spec = roster["bots"][item["opponent"]]
        source = ROOT/roster["opponentCheckout"] if spec["kind"] == "bounded-misty" else ROOT
        opponent = command_for(source, spec, read(ROOT/roster["manifest"]), seed+1000000, out/"opponent.jsonl")
    commands = [candidate, opponent]
    labels = ["Fogitos Paired Rollouts RC2", item["opponent"]]
    if item["color"] == "black":
        commands.reverse()
        labels.reverse()
    save(out/"commands.json", commands)
    isolation = []
    seat = limited_bot(isolated_bot(referee.Bot, isolation), base/"startup-slots",
                       p["resources"]["startupSlots"], out/"startup-admission.jsonl", 300)
    try:
        with patch.object(referee, "Bot", seat):
            replay = referee.run_match(*commands, base=clock["base"], increment=clock["increment"],
                max_plies=clock["maxPlies"], match_id=item["id"], white_name=labels[0], black_name=labels[1])
    finally:
        save(out/"isolation.json", isolation)
    save(out/"replay.json", replay)
    result = replay["result"]
    pts = {"1-0": float(item["color"]=="white"), "0-1": float(item["color"]=="black"), "1/2-1/2": .5}
    summary = dict(**item, result=result, score=pts.get(result), reason=replay["reason"],
                   failure=replay.get("failedSide"), plies=len(replay["frames"])-1)
    save(out/"summary.json", summary)
    groups = [[json.loads(line) for line in (out/(name+".jsonl")).read_text().splitlines()]
              for name in ("candidate", "opponent")]
    with patch.object(legacy, "audit_decision", decision_auditor(legacy.audit_decision, read(CONFIG))):
        report = closed_audit(replay, groups, summary, [parent_spec, spec], clock)
    traces = [r["rolloutChoice"] for r in groups[0] if "rolloutChoice" in r]
    frozen = [r for r in isolation if r["operation"]=="freeze"]
    assert frozen and all(r["sampledRssBytes"]<p["resources"]["rssGateGiB"]*1024**3 for r in frozen)
    assert all(all("T" in proc["state"] or "Z" in proc["state"] for proc in r["processes"]) for r in frozen)
    assert replay["reason"] != "Move limit reached"
    assert all(r["arenaLogging"]["droppedRecords"]==0 for r in groups[0])
    launch = read(out/"candidate.launch.json")
    assert launch["isolated"] and not launch["globalSitePackages"] and launch["candidate"]=="Fogitos Paired Rollouts RC2"
    report.update(passed=True, turns=len(groups[0]), compared=sum(len(t["pairs"])>=2 for t in traces),
                  switches=sum(t["applied"] for t in traces), pairs=sum(len(t["pairs"]) for t in traces))
    save(out/"audit.json", report)


def study(p, path):
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.continual_search.startup_admission import audit as audit_startups
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.guard_monotonic_games import run as parallel
    with compute_slot(p["id"]) as fd:
        out = ROOT/p["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json", p)
        pins = {**p["hashes"], **p["remoteHashes"]}
        def verify():
            for name, digest in pins.items():
                assert sha(ROOT/name)==digest, name
        try:
            verify()
            build(OUTPUT)
            for archive, digest, sub in ((PARENT, read(CONFIG)["parentSha256"], "release"),
                                         (OUTPUT, p["archiveSha256"], "candidate")):
                manifest = unpack(archive, out/sub, digest)
                for name, item in manifest["files"].items():
                    pins[str((out/sub/name).relative_to(ROOT))] = item["sha256"]
            capacity = hardware(p["resources"], p["resources"]["maximumWorkers"])
            save(out/"hardware.json", capacity)
            parallel.LANES = capacity["lanes"]
            os.sched_setaffinity(0, {cpu for lane in parallel.LANES for cpu in lane})
            slots = out/"startup-slots"
            slots.mkdir()
            for i in range(p["resources"]["startupSlots"]):
                (slots/str(i)).touch()
            attempts, scores = [], []
            def run(index, lane):
                item = p["games"][index]
                execution = parallel.run_logged([ROOT/p["python"], "-B", Path(__file__).resolve(),
                    "--plan", path.resolve(), "--game", str(index)], out/item["id"], lane,
                    timeout=p["maxGameSeconds"], slot_fd=fd)
                return dict(index=index, game=item["id"], ok=execution["returncode"]==0)
            def publish(row):
                attempts.append(row)
                index = row.get("index", row.get("spec"))
                summary = out/p["games"][index]["id"]/"game/summary.json"
                if summary.exists():
                    scores.append(read(summary))
                parallel.save(out/"progress.json", dict(attempts=attempts, games=scores))
            for stage in ("safety", "population"):
                indices = [i for i,g in enumerate(p["games"]) if g["stage"]==stage]
                rows = schedule(indices, parallel.LANES[:len(indices)], run, publish)
                assert len(rows)==len(indices) and all(row["ok"] for row in rows), stage
            audit = audit_startups(sorted(out.glob("*/game/startup-admission.jsonl")),p["resources"]["startupSlots"])
            assert audit["initializations"]==2*len(p["games"])
            save(out/"startup-audit.json", audit)
            totals = {}
            effects = Counter()
            for s in scores:
                a = read(out/s["id"]/"game/audit.json")
                if s["stage"]=="population":
                    for key in ("turns","compared","switches","pairs"):
                        effects[key] += a[key]
            for opponent in p["opponents"]:
                rows = [s for s in scores if s["stage"]=="population" and s["opponent"]==opponent]
                assert len(rows)==24 and sum(r["color"]=="white" for r in rows)==12 and not any(r["failure"] for r in rows)
                totals[opponent] = dict(points=sum(s["score"] for s in rows), games=len(rows),
                    W=sum(s["score"]==1 for s in rows), D=sum(s["score"]==.5 for s in rows), L=sum(s["score"]==0 for s in rows))
            verify()
            save(out/"gate.json", dict(results=totals, effects=dict(effects), archive=p["archiveSha256"],
                advanced=all(r["points"]>=15 for r in totals.values()) and effects["switches"]>0, confirmed=False))
        except BaseException as exc:
            save(out/"failure.json", dict(error=repr(exc)))
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.game is None:
        study(plan, args.plan)
    else:
        play(plan, args.game)

