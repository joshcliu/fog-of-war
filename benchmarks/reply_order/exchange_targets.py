"""Count short-lived and persistent material swings before designing counterfactual training."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot

VALUES = dict(p=1, n=3, b=3, r=5, q=9, k=0)
PREVIOUS = ROOT / "results/local-submission-material-history-2026-11-13-v1/review.json"
POPULATION = ROOT / "results/sketch5-submission-composition-2026-11-13-v1"


def balance(board, side):
    return sum(VALUES[p.lower()] * (1 if p.isupper() == (side == "white") else -1)
               for p in board if p != "-")


if __name__ == "__main__":
    with compute_slot("material target audit"):
        rows = []
        for g in read(PREVIOUS)["games"]:
            folder = POPULATION / g["id"] / "game"
            side = read(folder / "spec.json")["color"]
            source = folder / "replay.json"
            frames = read(source)["frames"]
            for swing in g["materialSwings"]:
                n = swing["ply"]
                before = balance(frames[n]["board"], side)
                assert before == swing["beforePosthoc"]
                assert balance(frames[n + 2]["board"], side) == swing["afterPosthoc"]
                values = [balance(frame["board"], side) - before for frame in frames[n + 2:n + 7]]
                # Require an actual next own decision after two more move pairs for a complete window.
                if n + 6 >= len(frames):
                    label = "ended before horizon"
                elif values[-1] < -3:
                    label = "still down more than three"
                else:
                    label = "recovered to within three or better"
                rows.append(dict(game=g["id"], score=g["score"], ply=n, response=swing["replyPosthoc"],
                                 rootSupport=swing["replyLegalInRootsPosthoc"], hidden=swing["replyOriginWasHidden"],
                                 balanceChangeByPly=values, category=label, replayHash=sha(source)))
        result = {key: dict(Counter(r["category"] for r in rows if target is None or target == r["score"]))
                  for key, target in [("all", None), ("win", 1), ("draw", 0.5), ("loss", 0)]}
        save(ROOT / "results/material-target-feasibility-2026-11-14.json",
             dict(archive=sha(PREVIOUS), code=sha(Path(__file__)), counts=result, events=rows, descriptiveOnly=True))
        print(result)
