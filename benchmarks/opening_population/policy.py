"""Private two-move plans for the complete-game opening population experiment."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"vendor/mit-starter"))
import chess
from uniform_random import ObservationTracker

PLANS = {
    "white-center": ("e2e4", "d2d4"),
    "white-queenside": ("d2d4", "c2c4"),
    "white-flank": ("g1f3", "g2g3"),
    "black-center": ("e7e6", "d7d5"),
    "black-caro": ("c7c6", "d7d5"),
    "black-flank": ("g8f6", "g7g6"),
}


class PrivatePlan:
    def __init__(self, side, label):
        self.white = side == "w"
        assert label.split("-")[0] == ("white" if self.white else "black")
        self.moves = PLANS[label]
        self.tracker = ObservationTracker(self.white)
        self.played = []

    def decide(self, views, native, source):
        for view in views:
            self.tracker.observe(view)
        allowed = {m.uci() for m in self.tracker.legal_moves()}
        assert native in allowed
        move = chess.Move.from_uci(native)
        occupant = views[-1][move.to_square]
        capture = (occupant.islower() if self.white else occupant.isupper()) or (
            views[-1][move.from_square].lower()=="p" and native[0]!=native[2])
        target = self.moves[len(self.played)]
        applies = (source == "search" and not capture and target in allowed
                   and (not self.played or self.played[0]==self.moves[0]))
        played = target if applies else native
        self.tracker.record_move(chess.Move.from_uci(played))
        self.played.append(played)
        return played, dict(planNative=native,planTarget=target,planApplied=applies)
