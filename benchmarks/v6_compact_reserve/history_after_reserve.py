"""Test full-history witnesses in the time left after v6 exhausts its saved boards."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options import full_history_study as history
from benchmarks.strategic_options.review_sighting_witnesses import board_text, position_key, step
from benchmarks.strategic_options.sighting_study import call_kernel, private_segment
from benchmarks.submission_composition.study import read, save, sha

ROOT = Path(__file__).resolve().parents[2]


def transcript(path, side):
    views, moves = [], []
    for line in path.read_text().splitlines():
        if line.startswith("move "):
            moves.append(line.split()[1])
        elif len(line) == 64:
            views.append(line)
        elif line not in {"begin", "turn", "last"}:
            raise ValueError("unexpected private event")
    own = ["-"] * (len(views) - 1)
    offset = int(side == "black")
    if len(range(offset, len(own), 2)) != len(moves):
        raise ValueError("incomplete own move history")
    own[offset::2] = moves
    return dict(views=views, own=own)


def compare(case, binary, plan):
    receipt = read(ROOT / plan["priorOutput"] / (case["id"] + "-private.json"))["siblings"]
    left = receipt["allowed"] - receipt["seconds"]
    row = dict(id=case["id"], side=case["side"], spareBoards=len(receipt["fens"]),
               parents=receipt["visitedParents"], remainingSeconds=left, attempts={})
    if receipt["fens"] or receipt["visitedParents"] != plan["parents"] or left < plan["minimumSeconds"]:
        return row
    segment = transcript(ROOT / case["wire"], case["side"])
    seed = case["nativeSeed"]
    budget = min(left, plan["maximumSeconds"])
    modes = ("guided", "hash") if seed % 2 else ("hash", "guided")
    for mode in modes:
        initial, _ = call_kernel(binary, case["side"], segment, [dict(fen=history.chess.STARTING_FEN, earlier=[])],
                                 [], mode == "guided", budget - plan["reserveSeconds"], seed)
        row["attempts"][mode] = dict(budget=budget, initial=initial)
    return row


def review(rows, cases, binary):
    totals = {mode: Counter() for mode in ("guided", "hash")}
    details = []
    for row, case in zip(rows, cases, strict=True):
        if not row["attempts"]:
            continue
        ply = (case["decision"] - 1) * 2 + int(case["side"] == "black")
        with gzip.open((ROOT / case["receipt"]).parent / "replay.json.gz", "rt") as stream:
            frames = json.load(stream)["frames"]
        side = case["side"]
        assert transcript(ROOT / case["wire"], side) == private_segment(frames, 0, ply, side)
        start = history.FowBoard()
        actual = start.copy(stack=False)
        for frame in frames[1:ply+1]:
            actual.push_uci(frame["move"])
        assert board_text(actual) == frames[ply]["board"]
        canonical = actual.fen(en_passant="fen", promoted=True)
        table = {}
        for mode, arm in row["attempts"].items():
            receipt = arm["initial"]
            ends = step([(start, Counter({position_key(start): 1}))], receipt, frames, 0, side, ply)
            count = len(ends)
            exact = any(board.fen(en_passant="fen", promoted=True) == canonical for board, _ in ends)
            timing_ok = receipt["processSeconds"] <= arm["budget"]
            support = []
            starts = []
            for witness in receipt["witnesses"]:
                b = history.FowBoard()
                earlier = []
                for move in witness["moves"]:
                    earlier.append(b.fen(en_passant="fen", promoted=True))
                    b.push_uci(move)
                starts.append(dict(fen=witness["fen"], earlier=earlier))
            for t in (ply, ply+2):
                # Require a real subsequent decision, with an accepted move after that frame.
                if t+3 >= len(frames):
                    break
                if starts:
                    segment = private_segment(frames, t, t+2, side)
                    follow, starts = call_kernel(binary, side, segment, starts, [], False, .45, case["nativeSeed"])
                    ends = step(ends, follow, frames, t, side, 2)
                    timing_ok = timing_ok and follow["processSeconds"] <= .50
                support.append(len(starts))
            values = dict(returned=count, exact=exact, later=support, deadlinesMet=timing_ok,
                          seconds=receipt["processSeconds"], visited=receipt["visited"], depth=receipt["depth"])
            table[mode] = values
            totals[mode].update(dict(cases=1, returned=int(count>0), exact=int(exact), witnesses=count,
                                     twoTurnsAvailable=int(len(support)==2),
                                     survivesTwo=int(len(support)==2 and support[-1]>0),
                                     deadlineMisses=int(not timing_ok)))
        details.append(dict(case=row["id"], ply=ply, side=side, modes=table))
    return dict(totals=totals, cases=details)


def main(path):
    plan = read(path)
    out = ROOT / plan["output"]
    for name, pin in plan["pins"].items():
        if sha(ROOT / name) != pin:
            raise ValueError("changed input " + name)
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", plan)
    try:
        binary = out / "recover"
        save(out / "build.json", history.compile_and_check(binary))
        cases = [c for c in read(ROOT/plan["priorPlan"])["cases"] if c["split"] == "held-out"]
        assert len(cases) == 13
        rows = [compare(c, binary, plan) for c in cases]
        save(out / "private.json", rows)
        report = review(rows, cases, binary)
        report.update(assigned=len(rows), bypassedWithBoards=sum(bool(r["spareBoards"]) for r in rows),
                      noHeadroom=sum(not r["spareBoards"] and not r["attempts"] for r in rows),
                      privateSha256=sha(out / "private.json"))
        gate = plan["minNewTwoTurnCases"]
        report["qualifyForIntegration"] = [mode for mode, v in report["totals"].items()
                                           if v["survivesTwo"] >= gate and v["deadlineMisses"] == 0]
        save(out / "summary.json", report)
        print(report["totals"], report["qualifyForIntegration"], flush=True)
    except BaseException as exc:
        save(out / "failure.json", dict(error=repr(exc)))
        raise


if __name__ == "__main__":
    with compute_slot("Full-history recovery after v6 exhausts its saved positions"):
        main(Path(sys.argv[1]))
