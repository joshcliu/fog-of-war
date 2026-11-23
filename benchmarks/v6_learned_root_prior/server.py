"""Persistent, private-only placement scorer attached to one native bot."""
import os
from pathlib import Path
import sys
import time

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[name] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from research.belief_runtime import PrivateInventory, ScoringDeadline
from research.belief_runtime_raw import PlacementScorer
from research.selfplay.private import PrivateStream


class History:
    def __init__(self, color, model):
        self.color = color
        self.stream = PrivateStream(color)
        self.model = PlacementScorer.load(model)
        self.captures = []
        self.view = None

    def consume(self, event):
        if len(event) == 64:
            self.view = event
            self.model.observe(self.stream.observe(event).features)
            return
        move = chess.Move.from_uci(event)
        target = self.view[move.to_square]
        enemy = "pnbrqk" if self.color else "PNBRQK"
        captured = target.lower() if target in enemy else None
        if self.view[move.from_square].lower() == "p" and target == "-" and move.from_square % 8 != move.to_square % 8:
            captured = "p"
        self.stream.record_move(event)
        if captured:
            self.captures.append((captured, (move.to_square % 8 + move.to_square // 8) % 2))

    def score(self, placements, end):
        if not self.stream.last_event.own_turn:
            raise RuntimeError("scoring outside actor decision")
        tokens = np.frombuffer("".join(placements).encode("ascii"), dtype=np.uint8).reshape(len(placements), 64) - ord("0")
        facts = PrivateInventory(self.color, self.stream.count - 1, 16 - len(self.captures), tuple(self.captures))
        return self.model.score(tokens, facts, deadline=end)


def main():
    history = History(sys.argv[1] == "w", sys.argv[2])
    offset = 0
    print("ready", flush=True)
    for line in sys.stdin:
        start, deadline, size, *rest = line.split()
        size = int(size)
        if int(start) != offset or len(rest) <= size:
            raise RuntimeError("invalid event offset or empty query")
        for event in rest[:size]:
            history.consume(event)
        offset += size
        try:
            values = history.score(rest[size:], float(deadline))
            result = " ".join(format(x, ".12g") for x in values)
        except ScoringDeadline:
            result = "expired"
        except ValueError:
            result = "invalid"
        print(offset, result, flush=True)


if __name__ == "__main__":
    main()
