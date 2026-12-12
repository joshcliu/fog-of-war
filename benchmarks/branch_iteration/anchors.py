"""Measure absolute strength of fixed private policies against three full search engines."""
import argparse
from collections import defaultdict
from pathlib import Path
import json
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

from benchmarks.submission_composition.study import read, save, sha, unpack


def play(plan, index):
    import referee
    from benchmarks.continual_search.startup_admission import limited_bot
    from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
    from benchmarks.misty_validation.contracts import command_for
    from benchmarks.selfplay_foundation.audit_wire import audit_game

    game = plan["games"][index]
    base = ROOT / plan["output"]
    folder = base / game["id"] / "game"
    folder.mkdir()
    weights = plan["models"][game["candidate"]]
    seat = game["white"]
    seed = game["seed"]
    student = [str(ROOT / plan["python"]), "-u", "-m", "benchmarks.branch_iteration.anchor_wire",
               str(folder / "student.jsonl"), "--model", str(ROOT / weights), "--seed", str(seed)]
    roster = read(ROOT / plan["rosterPlan"])
    metrics = folder / "opponent.jsonl"
    if game["opponent"] == "release":
        native = [str(ROOT / plan["nativePython"]), "-I", "-S", "-B", str(base / "release/launch.py"),
                  "--seed", str(seed + 1000000), "--metrics", str(metrics)]
    else:
        spec = roster["bots"][game["opponent"]]
        checkout = ROOT / roster["opponentCheckout"] if spec["kind"] == "bounded-misty" else ROOT
        native = command_for(checkout, spec, read(ROOT / roster["manifest"]), seed + 1000000, metrics)

    commands = [student, native] if seat else [native, student]
    labels = [game["candidate"], game["opponent"]] if seat else [game["opponent"], game["candidate"]]
    save(folder / "commands.json", commands)
    isolation = []
    bot = limited_bot(isolated_bot(referee.Bot, isolation), base / "startup-slots",
                      plan["startupSlots"], folder / "admission.jsonl")
    try:
        with patch.object(referee, "Bot", bot):
            replay = referee.run_match(*commands, white_name=labels[0], black_name=labels[1],
                                       base=180., increment=2., max_plies=1536, match_id=game["id"])
    finally:
        save(folder / "isolation.json", isolation)
    save(folder / "replay.json", replay)
    color = "white" if seat else "black"
    result = replay["result"]
    score = {"1-0": float(seat), "0-1": float(not seat), "1/2-1/2": .5}.get(result)
    save(folder / "score.json", dict(game=game, points=score, reason=replay["reason"],
                                     failedSide=replay.get("failedSide")))
    assert score is not None and not replay.get("failedSide") and not replay["warnings"]
    log = (folder / "student.jsonl").read_text()
    excerpt = replay["privateDiagnostics"][color]
    assert excerpt.strip() and (log.startswith(excerpt) or log.endswith(excerpt))
    verified = dict(replay, privateDiagnostics={**replay["privateDiagnostics"], color: log})
    audit = audit_game(verified, seat, plan["remoteHashes"][weights], isolation, memory_gib=8)
    opponent_rows = [json.loads(line) for line in metrics.read_text().splitlines() if line.strip()]
    expected = [frame["move"] for frame in replay["frames"][2 if seat else 1::2]]
    assert [row["move"] for row in opponent_rows] == expected
    save(folder / "audit.json", dict(**audit, nativeDecisions=len(expected)))


def study(plan, path):
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.startup_admission import audit as audit_startups
    from benchmarks.continuation_value.study_v3 import hardware
    from benchmarks.guard_monotonic_games import run as execution
    from benchmarks.misty_issue_combination.parallel_remainder import schedule

    base = ROOT / plan["output"]
    with compute_slot(plan["id"]) as slot:
        base.mkdir(exist_ok=False)
        save(base / "protocol.json", plan)
        pins = {**plan["hashes"], **plan["remoteHashes"]}
        def verify():
            for name, digest in pins.items():
                assert sha(ROOT / name) == digest, name
        verify()
        unpack(ROOT / plan["archive"], base / "release", pins[plan["archive"]])
        allocation = hardware(plan)
        save(base / "hardware.json", allocation)
        execution.LANES = allocation["lanes"]
        directory = base / "startup-slots"
        directory.mkdir()
        for n in range(plan["startupSlots"]):
            (directory / str(n)).touch(exist_ok=False)
        def run(index, lane):
            game = plan["games"][index]
            receipt = execution.run_logged([ROOT / plan["driverPython"], "-B", Path(__file__).resolve(),
                                           "--plan", path, "--game", str(index)], base / game["id"], lane,
                                          timeout=2400, slot_fd=slot)
            return dict(index=index, ok=receipt["returncode"] == 0, game=game["id"])
        def publish(row):
            with (base / "progress.jsonl").open("a") as stream:
                stream.write(json.dumps(row) + "\n")
        lanes = allocation["lanes"]
        rows = schedule(range(3), lanes[:3], run, publish)
        assert len(rows) == 3 and all(row["ok"] for row in rows)
        rows.extend(schedule(range(3, len(plan["games"])), lanes, run, publish))
        assert len(rows) == len(plan["games"]) and all(row["ok"] for row in rows)
        starts = audit_startups(sorted(base.glob("*/game/admission.jsonl")), plan["startupSlots"])
        assert starts["initializations"] == 2 * len(rows)
        verify()
        totals = defaultdict(dict)
        for game in plan["games"]:
            score = read(base / game["id"] / "game/score.json")
            assert score["game"] == game and not score["failedSide"]
            scores = totals[game["opponent"]].setdefault(game["candidate"], [])
            scores.append(score["points"])
        save(base / "result.json", dict(
            completed=len(rows), anchorOnly=True, startupAudit=starts,
            points={o:{k:dict(points=sum(v), games=len(v)) for k,v in models.items()} for o,models in totals.items()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    if args.game is None:
        study(read(args.plan), args.plan.resolve())
    else:
        play(read(args.plan), args.game)
