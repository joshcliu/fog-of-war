"""Actor-facing information. No full board, opponent move or reward is accepted."""
from dataclasses import dataclass
from pathlib import Path
import sys

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
from uniform_random import ObservationTracker

SYMBOLS = "PNBRQKpnbrqk"
PROMOTIONS = (None, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
CHANNELS = 23


@dataclass(frozen=True)
class PrivateEvent:
    features: np.ndarray
    own_turn: bool
    moves: tuple[str, ...]
    actions: np.ndarray


class PrivateStream:
    """The real protocol supplies one observation before each ply, to both sides.

    Ply parity is public. Only the immediately preceding *own* action is encoded.
    Hidden moves are not inserted into the stream, even during training.
    """
    def __init__(self, side: bool):
        self.side = side
        self.tracker = ObservationTracker(side)
        self.count = 0
        self.pending_move = None
        self.last_event = None
        self.action_recorded = False

    def canonical(self, square: int) -> int:
        return square if self.side else square ^ 56

    def observe(self, view: str) -> PrivateEvent:
        # Missing our action is a protocol/rollout bug, not an empty-belief event.
        if self.last_event is not None and self.last_event.own_turn and not self.action_recorded:
            raise ValueError("Own decision must be recorded before the next observation")
        self.tracker.observe(view)
        own_turn = ((self.count % 2) == 0) == self.side
        planes = np.zeros((CHANNELS, 64), dtype=np.float32)
        for square, char in enumerate(view):
            dst = self.canonical(square)
            symbol = char if self.side else char.swapcase()
            if symbol in SYMBOLS:
                planes[SYMBOLS.index(symbol), dst] = 1
            planes[12, dst] = char != "?"
        if self.pending_move is not None:
            move = self.pending_move
            planes[13, self.canonical(move.from_square)] = 1
            planes[14, self.canonical(move.to_square)] = 1
            if move.promotion:
                planes[14 + PROMOTIONS.index(move.promotion), :] = 1
        rank = 0 if self.side else 7
        for channel, file in ((19, 0), (20, 7)):
            planes[channel, :] = bool(self.tracker.rights & chess.BB_SQUARES[chess.square(file, rank)])
        planes[21, :] = own_turn
        planes[22, :] = self.count == 0
        moves = sorted(self.tracker.legal_moves(), key=lambda m: m.uci()) if own_turn else []
        if own_turn and not moves:
            raise ValueError("Nonterminal decision has no privately derived legal moves")
        actions = np.asarray([(self.canonical(m.from_square), self.canonical(m.to_square),
                               PROMOTIONS.index(m.promotion)) for m in moves], dtype=np.int64).reshape(-1, 3)
        features = planes.reshape(CHANNELS, 8, 8)
        features.setflags(write=False)
        actions.setflags(write=False)
        event = PrivateEvent(features, own_turn, tuple(m.uci() for m in moves), actions)
        self.count += 1
        self.pending_move = None
        self.last_event = event
        self.action_recorded = False
        return event

    def record_move(self, uci: str) -> None:
        if self.last_event is None or not self.last_event.own_turn or self.action_recorded:
            raise ValueError("Unexpected or duplicate own action")
        if uci not in self.last_event.moves:
            raise ValueError("Action not in the private legal set")
        move = chess.Move.from_uci(uci)
        self.tracker.record_move(move)
        self.pending_move = move
        self.action_recorded = True


def pad_actions(events):
    """Pad decision events only. Passive observations have no action mask."""
    if not events or any(not e.own_turn or not e.moves for e in events):
        raise ValueError("Expected nonempty decision events")
    width = max(len(e.moves) for e in events)
    actions = np.zeros((len(events), width, 3), dtype=np.int64)
    mask = np.zeros((len(events), width), dtype=np.bool_)
    for i, event in enumerate(events):
        actions[i, :len(event.moves)] = event.actions
        mask[i, :len(event.moves)] = True
    return actions, mask
