"""Play a fresh ordinary opening and isolate one private target for two offline solves."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import Bot, FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.belief_value.data import read, save, sha
from benchmarks.continual_search.startup_admission import limited_bot
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.misty_validation.contracts import command_for
from benchmarks.opponent_portfolio.policy import challenger


def collect(plan, case, folder, slots):
    board = FowBoard()
    clocks = [180., 180.]
    repetitions = Counter({position_key(board): 1})
    own = case["side"] == "white"
    candidate = [str(ROOT / plan["nativePython"]), "-I", "-S", "-B", str(ROOT / plan["payload"] / "launch.py")]
    private = {s: dict(observations=[], ownMoves={}, side=s) for s in ("white", "black")}
    history = []
    roster = read(ROOT / plan["rosterPlan"])
    isolation = []
    limited = limited_bot(isolated_bot(Bot, isolation), slots, 2, folder / "startup.jsonl", 300)
    with ExitStack() as stack:
        stack.callback(save, folder / "isolation.json", isolation)
        bots = {}
        for white in (True, False):
            side = "white" if white else "black"
            seed = case["seed"] + int(not white)
            metrics = folder / (side + ".jsonl")
            if white == own or case["opponent"] == "release":
                argv = [*candidate, "--seed", str(seed), "--metrics", str(metrics)]
            else:
                argv = command_for(ROOT / roster["opponentCheckout"], roster["bots"]["misty-resolve"],
                                   read(ROOT / roster["manifest"]), seed, metrics)
            save(folder / (side + "-command.json"), argv)
            bot = limited(argv, white, 180., 2.)
            bots[white] = bot
            stack.callback(bot.close)
        for ply in range(case["ply"] + 1):
            assert not any(bot.failure for bot in bots.values())
            terminal = outcome(board, repetitions)
            if terminal:
                save(folder / "prefix.json", history)
                return dict(status="terminated before target", ply=ply, terminal=terminal)
            for white, bot in bots.items():
                side = "white" if white else "black"
                text = observation(board, white)
                private[side]["observations"].append(text)
                bot.observe(text, ply)
            side = "white" if board.turn else "black"
            index = int(not board.turn)
            if ply == case["ply"]:
                assert board.turn == own
                save(folder / "prefix.json", history)
                for i, seat in enumerate(("white", "black")):
                    save(folder / (seat + "-private.json"), dict(**private[seat], clock=clocks[i]))
            uci, elapsed = bots[board.turn].move(clocks[index])
            legal = sorted(m.uci() for m in fow_moves(board))
            assert uci in legal and 0 <= elapsed < clocks[index]
            if ply == case["ply"]:
                with (folder / (side + ".jsonl")).open() as log:
                    rows = list(map(json.loads, log))
                row = rows[-1]
                assert row["ply"] == ply and row["move"] == uci
                assert abs(row["inputClockSeconds"] - clocks[index]) <= .002
                assert not any(str(r.get("error") or "").startswith("search integrity:") for r in rows)
                alt = challenger(row, legal) if row["source"] in ("search", "search_checkpoint") else None
                return dict(status="eligible" if alt else "no eligible alternate", ply=ply,
                            source=row["source"], original=uci, alternative=alt, clock=clocks[index],
                            rootSeconds=elapsed, originalIterations=row["iterations"], originalNodes=row["treeNodes"],
                            originalValues=(row.get("kingGuard") or {}).get("values", {}))
            private[side]["ownMoves"][str(ply)] = uci
            history.append(dict(move=uci, elapsed=elapsed))
            clocks[index] += 2. - elapsed
            board.push_uci(uci)
            repetitions[position_key(board)] += 1


def run(plan, case, folder):
    slots = ROOT / plan["output"] / "startup-slots"
    opening = collect(plan, case, folder, slots)
    save(folder / "opening.json", opening)
    result = dict(index=case["index"], status=opening["status"], changed=False)
    if opening["status"] != "eligible":
        return result
    private = folder / (case["side"] + "-private.json")
    trials = {}
    for label, multiple in (("control", 1), ("teacher", 4)):
        outfile = folder / (label + ".json")
        argv = [str(ROOT / plan["nativePython"]), "-I", "-S", "-B", str(ROOT / "benchmarks/search_corrections/teacher.py"),
                str(ROOT / plan["payload"]), str(private), str(outfile), str(case["solveSeed"]), str(multiple), str(slots)]
        with (folder / (label + ".log")).open("x") as log:
            # Teacher startup is offline. Its own restored history and solve have hard time limits.
            subprocess.run(argv, cwd=folder, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=465)
        trials[label] = read(outfile)
        assert trials[label]["transcriptSha256"] == sha(private)
    control, teacher = trials["control"], trials["teacher"]
    assert control["status"] == teacher["status"] or "restore timeout" in (control["status"], teacher["status"])
    if teacher["status"] != "searched" or control["status"] != "searched":
        return dict(**result, reason="private reconstruction unavailable")
    assert (teacher["worlds"], teacher["digest"], teacher["legal"]) == (control["worlds"], control["digest"], control["legal"])
    first, alt = opening["original"], opening["alternative"]
    if not teacher["roots"] or not control["roots"] or any(a not in t["values"] for t in trials.values() for a in (first, alt)):
        return dict(**result, reason="incomplete root comparison")
    assert teacher["roots"] == control["roots"], "paired solve roots changed"
    gaps = {k: v["values"][alt] - v["values"][first] for k, v in trials.items()}
    result.update(reason="complete paired values", gaps=gaps, changed=gaps["teacher"] > 0,
                  controlChanged=gaps["control"] > 0, roots=len(teacher["roots"]),
                  iterations={k:v["iterations"] for k,v in trials.items()}, nodes={k:v["nodes"] for k,v in trials.items()})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("index", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    case = plan["cases"][args.index]
    assert case["split"] == "discovery" and case["index"] == args.index
    folder = ROOT / plan["output"] / case["id"]
    save(folder / "result.json", run(plan, case, folder))
