"""Two Black development plans. Only own views and committed moves enter the policy."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
from uniform_random import ObservationTracker
import chess

PLANS = {"caro": ("c7c6", "d7d5"), "fianchetto": ("g8f6", "g7g6")}


class Opening:
    def __init__(self, name):
        self.moves = PLANS[name]
        self.tracker = ObservationTracker(False)
        self.previous = []

    def apply(self, views, native, source):
        turn = len(self.previous)
        for view in views:
            self.tracker.observe(view)
        legal = {move.uci() for move in self.tracker.legal_moves()}
        if native not in legal:
            raise RuntimeError("Native opening action absent from private legal menu")
        wanted = self.moves[turn]
        view = views[-1]
        current = chess.Move.from_uci(native)
        capture = (view[current.to_square].isupper() or
                   (view[current.from_square] == "p" and native[0] != native[2]))
        use = (source == "search" and wanted in legal and
               (not self.previous or self.previous[0] == self.moves[0]) and not capture)
        chosen = wanted if use else native
        self.tracker.record_move(chess.Move.from_uci(chosen))
        self.previous.append(chosen)
        return chosen, {"openingNative":native, "openingTarget":wanted, "openingApplied":use}
