"""Check exact opening posteriors from private inputs on archived student games."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import torch
from referee import FowBoard, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import save, read, sha
from research.branch_iteration import private_logits
from research.branch_worlds import conditional_histories
from research.selfplay.bot import load


def transcript(moves, side):
    board = FowBoard()
    views = [observation(board, side)]
    own = {}
    for ply, action in enumerate(moves):
        if board.turn == side:
            own[ply] = action
        board.push_uci(action)
        views.append(observation(board, side))
    return tuple(views), own


def main():
    cohort = ROOT / "results/sketch5-private-policy-iteration-2026-11-15-v1"
    output = ROOT / "results/local-whole-policy-private-worlds-2026-11-15-v1"
    with compute_slot("private-policy-opening-worlds"):
        output.mkdir(exist_ok=False)
        p = read(cohort / "protocol.json")
        model_file = ROOT / p["models"]["start"]
        assert sha(model_file) == p["remoteHashes"][p["models"]["start"]]
        specs = [g for g in p["evaluations"] if g["opponent"] == "start" and g["candidate"] == "start" and g["pair"] < 4]
        save(output / "plan.json", dict(modelHash=sha(model_file), budgetPerInput=30000,
             pairedDevelopmentOrigins=[[73,105],[113,225]], validationGames=specs,
             validationPly={"white":4,"black":5}, sourceHash=sha(ROOT/"research/branch_worlds.py"),
             criterion="Require identical private input and both recorded histories in each paired development case. On all eight prespecified evaluation games, reconstruct every positive-probability opening history exactly, validate normalization, legality and include the actual hidden prefix. Refuse at work limit. Opening-only representation check; no calibration or strength claim."))
        torch.set_num_threads(1)
        model = load(model_file)
        @lru_cache(maxsize=4096)
        def distribution(side, views, previous):
            with torch.inference_mode():
                menu, logits = private_logits(model, views, side, dict(previous))
                return dict(zip(menu, logits.double().softmax(-1).tolist(), strict=True))
        def opponent(side, views, previous):
            return distribution(side, views, tuple(previous.items()))
        jobs = []
        for first,second in ((73,105),(113,225)):
            a,b = [read(cohort / "forks" / f"{i:04d}.json") for i in (first,second)]
            assert a["views"] == b["views"] and a["own"] == b["own"]
            jobs.append((f"development-{first}-{second}", False, [a["prefix"],b["prefix"]]))
        for g in specs:
            row = read(cohort / "games" / f"{g['index']:04d}.json")
            assert row["spec"] == g
            ply = 4 if g["white"] else 5
            if len(row["moves"]) <= ply:
                raise ValueError("A prespecified game ended before the requested decision")
            jobs.append((f"validation-{g['index']}",g["white"],[row["moves"][:ply]]))
        results = []
        for name, side, recorded in jobs:
            views, own = transcript(recorded[0], side)
            assert all(transcript(moves, side) == (views,own) for moves in recorded)
            paths, expanded = conditional_histories(side, views, own, opponent, 30000)
            try:
                conditional_histories(side, views, own, opponent, 1)
            except OverflowError:
                pass
            else:
                raise AssertionError("Expected refusal at tiny budget")
            assert math.isclose(sum(z.probability for z in paths),1.,abs_tol=1e-10)
            mass = defaultdict(float)
            for z in paths:
                assert transcript(z.moves,side) == (views,own)
                assert transcript(z.moves,not side)[0] == z.opponent_views
                mass[position_key(z.board)] += z.probability
            probabilities = {z.moves:z.probability for z in paths}
            assert all(probabilities[tuple(moves)] > 0 for moves in recorded)
            results.append(dict(name=name,histories=len(paths),boards=len(mass),expansions=expanded,
                                effectiveBoards=1/sum(x*x for x in mass.values()),
                                actualHistoryMass=[probabilities[tuple(moves)] for moves in recorded]))
        save(output / "audit.json",dict(passed=True,results=results))
        print([(r["name"],r["boards"]) for r in results])


if __name__ == "__main__":
    main()
