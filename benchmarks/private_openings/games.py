"""Fresh full games with the frozen release and the native auxiliary opponent."""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import limited_bot, audit as audit_startups
from benchmarks.guard_monotonic_games import run as parallel
from benchmarks.misty_goal_roster.match import closed_audit
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_validation.contracts import command_for
from benchmarks.private_openings.policy import history_key
from benchmarks.submission_composition.study import read, save, sha, unpack

HERE = Path(__file__).resolve().parent


def command(plan, mode, seed, metrics):
    package = ROOT / plan["output"] / "package"
    args = [str(ROOT / plan["python"]), "-I", "-S", "-B"]
    if mode == "release":
        args += [str(package / "launch.py")]
    else:
        args += [str(HERE / "wire.py"), "--payload", str(package)]
        if mode == "candidate":
            args += ["--book", str(ROOT / plan["book"])]
        elif mode != "disabled":
            raise ValueError(mode)
    return args + ["--seed", str(seed), "--metrics", str(metrics)]


def metrics(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def preflight(plan, out):
    board = referee.FowBoard()
    view = referee.observation(board, True)
    receipts = {}
    for mode in ("release", "disabled", "candidate"):
        path = out / (mode + "-first.jsonl")
        bot = referee.Bot(command(plan, mode, plan["preflightSeed"], path), True, 180, 2)
        try:
            bot.observe(view, 0)
            played, _ = bot.move(180)
        finally:
            bot.close()
        row, = metrics(path)
        assert row["move"] == played and chess.Move.from_uci(played) in referee.fow_moves(board)
        assert row["error"] is None and row["source"] == ("book" if mode == "candidate" else "search")
        receipts[mode] = {k: row[k] for k in ("move", "ply", "source", "digest",
                                              "endpoint", "policyAction", "currentWorlds")}
        if mode == "candidate":
            assert row["privateOpening"] == dict(key=history_key("white", [view], []), suggested="d2d4")
    assert receipts["release"] == receipts["disabled"] and receipts["release"]["move"] == "e2e4"
    assert receipts["candidate"]["move"] == "d2d4" and receipts["candidate"]["policyAction"] == "private-opening:pre"
    for key in ("endpoint", "digest", "currentWorlds"):
        assert receipts["release"][key] == receipts["candidate"][key]
    save(out / "preflight.json", receipts)


def audit_book(replay, seat, rows, table):
    from benchmarks.private_openings.study import decisions
    by_ply = {row["ply"]: row for row in rows}
    counters = dict(keysVisited=0, suggested=0, committed=0, skipped=0)
    for ply, key, legal, move, _, _ in decisions(replay["frames"], seat):
        row = by_ply[ply]
        assert row["move"] == move and move in legal
        attempt = row.get("privateOpening")
        if attempt is None:
            counters["skipped"] += 1
            assert row["source"] in ("emergency", "search_checkpoint")
            continue
        counters["keysVisited"] += 1
        suggested = table.get(key, {}).get("move")
        assert attempt == dict(key=key, suggested=suggested)
        if suggested:
            assert suggested in legal
            counters["suggested"] += 1
            if row["source"] == "book" and row["policyAction"] == "private-opening:pre":
                counters["committed"] += int(move == suggested)
    assert all("privateOpening" not in row and row["policyAction"] != "private-opening:pre"
               for row in rows if row["ply"] >= 8 and row["source"] in ("search", "book"))
    return counters


def play(plan, index):
    game = plan["games"][index]
    out = ROOT / plan["output"] / game["id"] / "game"
    out.mkdir()
    roster = read(ROOT / plan["rosterPlan"])
    seed = game["seed"]
    candidate_spec = roster["bots"]["candidate"]
    candidate = command(plan, "candidate", seed, out / "candidate.jsonl")
    other_path = out / "opponent.jsonl"
    if game["opponent"] == "release":
        spec = candidate_spec
        opponent = command(plan, "release", seed + 1000000, other_path)
    else:
        spec = roster["bots"][game["opponent"]]
        assert spec["kind"] == "native-auxiliary"
        opponent = command_for(ROOT, spec, read(ROOT / roster["manifest"]), seed + 1000000, other_path)
    argv = [candidate, opponent] if game["color"] == "white" else [opponent, candidate]
    labels = ["Private opening", game["opponent"]]
    if game["color"] == "black":
        labels.reverse()
    save(out / "commands.json", argv)
    isolation = []
    clock = plan["clocks"][game["stage"]]
    bot = limited_bot(isolated_bot(referee.Bot, isolation), ROOT / plan["output"] / "startup-slots",
                      plan["resources"]["startupSlots"], out / "startup-admission.jsonl", 300)
    try:
        with patch.object(referee, "Bot", bot):
            replay = referee.run_match(*argv, base=clock["base"], increment=clock["increment"],
                                       max_plies=clock["maxPlies"], match_id=game["id"],
                                       white_name=labels[0], black_name=labels[1])
    finally:
        save(out / "isolation.json", isolation)
    save(out / "replay.json", replay)
    result = replay["result"]
    scores = {"1-0": float(game["color"] == "white"), "0-1": float(game["color"] == "black"), "1/2-1/2": .5}
    summary = dict(**game, score=scores.get(result), result=result, reason=replay["reason"],
                   failure=replay.get("failedSide"), plies=len(replay["frames"]) - 1)
    save(out / "summary.json", summary)
    groups = [metrics(out / "candidate.jsonl"), metrics(other_path)]
    opening = audit_book(replay, game["color"], groups[0], read(ROOT / plan["book"]))
    # The historical auditor recognizes exactly two upstream book entries. Check
    # our additional entries against the independently reconstructed private key.
    # Legacy entries, native turns, clocks and replay checks still use its code.
    from benchmarks.misty_v1_opponents import match as legacy
    original_audit = legacy.audit_decision
    def audit_decision(row, observation, side):
        if row.get("policyAction") != "private-opening:pre" or row["source"] != "book":
            return original_audit(row, observation, side)
        assert side == game["color"] and row["ply"] < 8
        assert row["privateOpening"]["suggested"] == row["move"]
        assert row["currentWorlds"] > 0 and row["error"] is None
        assert row["iterations"] == row["treeNodes"] == 0 and not row["roots"]
        assert not row["commits"] and not row["guards"] and not row["searchInterrupted"]
        assert not row["guardIncomplete"] and not row["retainedCommitUsed"]
        assert row["kingGuard"] is None and row["snapshot"]["digest"] == row["digest"]
        return 0
    with patch.object(legacy, "audit_decision", audit_decision):
        report = closed_audit(replay, groups, summary, [candidate_spec, spec], clock)
    assert replay["reason"] != "Move limit reached"
    report["startup"] = audit_startup(replay)
    frozen = [r for r in isolation if r["operation"] == "freeze"]
    assert frozen and all(r["sampledRssBytes"] < plan["resources"]["rssGateGiB"] * 1024**3 for r in frozen)
    assert all(all("T" in p["state"] or "Z" in p["state"] for p in r["processes"]) for r in frozen)
    report["opening"] = opening
    if game["color"] == "white":
        assert groups[0][0]["move"] == "d2d4" and groups[0][0]["policyAction"] == "private-opening:pre"
    save(out / "audit.json", report)


def study(plan, path):
    with compute_slot(plan["id"]) as fd:
        out = ROOT / plan["output"]
        out.mkdir(exist_ok=False)
        pins = {**plan["hashes"], **plan["remoteHashes"]}
        def verify():
            for name, digest in pins.items():
                assert sha(ROOT / name) == digest, name
        try:
            verify()
            save(out / "protocol.json", plan)
            manifest = unpack(ROOT / plan["archive"], out / "package", plan["archiveSha256"])
            for name, entry in manifest["files"].items():
                pins[str((out / "package" / name).relative_to(ROOT))] = entry["sha256"]
            save(out / "pins.json", pins)
            resources = plan["resources"]
            capacity = hardware(resources, resources["maximumWorkers"])
            save(out / "hardware.json", capacity)
            parallel.LANES = capacity["lanes"]
            os.sched_setaffinity(0, {cpu for lane in parallel.LANES for cpu in lane})
            slots = out / "startup-slots"
            slots.mkdir()
            for i in range(resources["startupSlots"]):
                (slots / str(i)).touch()
            preflight(plan, out)
            attempts = []
            def run(index, lane):
                spec = plan["games"][index]
                result = parallel.run_logged([ROOT / plan["python"], "-B", Path(__file__).resolve(),
                                              "--plan", path.resolve(), "--game", str(index)],
                        out / spec["id"], lane, timeout=plan["maxGameSeconds"], slot_fd=fd)
                return dict(index=index, game=spec["id"], ok=result["returncode"] == 0)
            def publish(row):
                attempts.append(row)
                parallel.save(out / "progress.json", dict(completedAttempts=len(attempts), attempts=attempts))
            for phase in ("safety", "population"):
                indices = [i for i, spec in enumerate(plan["games"]) if spec["stage"] == phase]
                rows = schedule(indices, parallel.LANES[:len(indices)], run, publish)
                assert len(rows) == len(indices) and all(r["ok"] for r in rows), phase
                if phase == "safety":
                    assert all((out / plan["games"][i]["id"] / "game/audit.json").is_file() for i in indices)
            startups = audit_startups(sorted(out.glob("*/game/startup-admission.jsonl")), resources["startupSlots"])
            assert startups["initializations"] == 2 * len(plan["games"])
            save(out / "startup-audit.json", startups)
            totals = {}
            for opponent in plan["opponents"]:
                games = [read(out / s["id"] / "game/summary.json") for s in plan["games"]
                         if s["stage"] == "population" and s["opponent"] == opponent]
                assert len(games) == 24 and sum(g["color"] == "white" for g in games) == 12
                assert all(g["failure"] is None for g in games)
                totals[opponent] = dict(points=sum(g["score"] for g in games), games=24, forfeits=0)
            verify()
            save(out / "gate.json", dict(passed=all(r["points"] >= 15 for r in totals.values()),
                                         totals=totals, confirmation=False))
        except BaseException as exc:
            save(out / "failure.json", dict(reason=repr(exc)))
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    protocol = read(args.plan)
    if args.game is None:
        study(protocol, args.plan)
    else:
        play(protocol, args.game)
