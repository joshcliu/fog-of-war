"""Evaluate predeclared private opening choices with independent fitting and validation seeds."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import os
from pathlib import Path
import sys

from benchmarks.v7_information_cost import private_book_roster as enrollment
from benchmarks.v7_information_cost import queen_memory as study

base = study.base
OUT = base.ROOT / "results/local-v7-private-action-book-transfer-2026-11-22-v1"
SCORE = {"1-0": 1.0, "1/2-1/2": 0.5, "0-1": 0.0}


def play_pair(task):
    phase, case, world, fen, seed = task
    path = min(case["worlds"][fen], key=lambda moves: sha256(
        (str(seed) + "|" + " ".join(moves)).encode()).digest())
    prefix = study.live.Game()
    for move in path:
        prefix.clocks[prefix.seat] = 178.0
        assert study.live.commit(prefix, {"move": move}) is None
    assert prefix.board.fen(en_passant="fen", promoted=True) == fen
    assert [f[case["side"]] for f in prefix.frames] == case["views"]
    assert all(path[int(i)] == move for i, move in case["ownMoves"].items())
    assert prefix.clocks == [180., 180.]
    dest = OUT / phase / str(case["index"]) / str(world)
    dest.mkdir(parents=True)
    receipts = []
    points = {}
    games = {}
    for arm in sorted(case["moves"], key=lambda m: sha256(f"{seed}|{world}|{m}".encode()).digest()):
        fork = dict(side=case["side"], ply=case["ply"], prefix=prefix.frames, postDecisionClocks=prefix.clocks,
                    futureSeeds=[seed], native=arm, expert=next(m for m in case["moves"] if m != arm))
        with ExitStack() as scope:
            board, seats, history = study.replay_private_prefix(
                {"stockfish": str(base.ENGINE)}, fork, base.OUT / "pristine", 24, scope)
            assert seats[board.seat].context[1] == arm
            assert study.live.commit(board, {"move": arm}) is None and board.clocks == [180., 180.]
            outcome = study.live.play(board, seats, 800)
            if outcome is None:
                raise RuntimeError("Continuation exceeded 800 plies")
            study.live.log_game(dest, arm, board, outcome)
            study.audit_frames(dict(frames=board.frames, **outcome), 800)
            receipts.append(history[-1])
            white = SCORE[outcome["result"]]
            points[arm] = white if case["side"] == "white" else 1. - white
            games[arm] = dict(outcome=outcome, sha256=base.hash_file(dest / (arm + ".json.gz")))
    assert receipts[0] == receipts[1] and receipts[0]["positions"] == len(case["worlds"])
    result = dict(key=case["key"], fen=fen, path=path, seed=seed, ordinary=receipts[0], games=games, points=points)
    base.save(dest / "pair.json", result)
    return result


def stage(phase, cases, seed):
    tasks = [(phase, c, i, fen, seed+c["index"]) for c in cases for i, fen in enumerate(sorted(c["worlds"]))]
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(play_pair, tasks))
    totals = defaultdict(dict)
    for c in cases:
        group = [r for r in rows if r["key"] == c["key"]]
        assert {r["fen"] for r in group} == set(c["worlds"])
        assert all(r["ordinary"] == group[0]["ordinary"] for r in group)
        totals[c["key"]] = {m: sum(r["points"][m] for r in group) for m in c["moves"]}
    failures = sum(bool(g["outcome"]["failedSide"]) for r in rows for g in r["games"].values())
    result = dict(points=totals, failures=failures, games=2*len(rows))
    base.save(OUT / (phase+".json"), result)
    return result


def main():
    with base.compute_slot(OUT.name):
        roster = base.read(enrollment.OUT / "roster.json")
        assert roster["passed"] and not OUT.exists()
        pins = base.read(enrollment.OUT / "build.json")
        assert base.hash_file(base.OUT / "pristine") == pins["native"]
        assert base.hash_file(base.ENGINE) == pins["engine"]
        assert all(base.hash_file(base.MODEL/n) == h for n,h in pins["model"].items())
        assert base.hash_file(enrollment.HERE / "private-book-pilot.json") == pins["protocol"]
        os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,
                          FOW_PRIOR_SCRIPT=str(study.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        OUT.mkdir()
        base.save(OUT / "manifest.json", dict(roster=base.hash_file(enrollment.OUT/"roster.json"),
                  runner=base.hash_file(Path(__file__)), protocol=pins["protocol"], build=pins))
        cases = roster["cases"]
        train = stage("train", cases, 2695260000)
        chosen = {c["key"]: max(c["moves"], key=train["points"][c["key"]].get) for c in cases}
        base.save(OUT / "choices.json", chosen)
        lock = base.hash_file(OUT / "choices.json")
        validation = stage("validation", cases, 2695265000)
        assert base.hash_file(OUT/"choices.json") == lock
        changes = []
        for c in cases:
            points = validation["points"][c["key"]]
            first = c["moves"][0]
            picked = chosen[c["key"]]
            changes.append(dict(game=c["game"], side=c["side"], first=first, picked=picked, worlds=len(c["worlds"]),
                                validationGain=points[picked]-points[first], selected=points[picked], control=points[first]))
        gain = sum(r["validationGain"]/r["worlds"] for r in changes)/len(changes)
        failures = train["failures"] + validation["failures"]
        passed = (not failures and sum(r["picked"]!=r["first"] for r in changes)>=2 and
                  sum(r["validationGain"]>0 for r in changes)>=2 and gain>0)
        result = dict(cases=changes, equalOriginMeanGain=gain, games=train["games"]+validation["games"],
                      failures=failures, choicesSha256=lock, passes=passed)
        base.save(OUT/"result.json", result)
        print(result, flush=True)


if __name__ == "__main__":
    main()
