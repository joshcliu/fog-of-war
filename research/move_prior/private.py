"""Only current permitted private inputs enter the memoryless predictor."""
from dataclasses import dataclass
from pathlib import Path
import sys

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from uniform_random import ObservationTracker, candidates

SYMBOLS = 'PNBRQKpnbrqk'
PROMOTIONS = (None, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
CHANNELS = 15


@dataclass(frozen=True)
class View:
    features: np.ndarray
    actions: np.ndarray
    moves: tuple[str, ...]
    private_fen: str
    observation: str


def encode(view: str, side: bool, rights: int, legal: list[chess.Move], private_fen: str) -> View:
    if len(view) != 64 or not set(view) <= set(SYMBOLS+'?-'):
        raise ValueError('Invalid private observation')
    if not legal or len({m.uci() for m in legal}) != len(legal):
        raise ValueError('A decision needs a nonempty distinct private action set')
    canon = lambda q: q if side else q ^ 56
    planes = np.zeros((CHANNELS, 64), dtype=np.uint8)
    for square, char in enumerate(view):
        symbol = char if side else char.swapcase()
        if symbol in SYMBOLS:
            planes[SYMBOLS.index(symbol), canon(square)] = 1
        planes[12, canon(square)] = char != '?'
    rank = 0 if side else 7
    for channel, file in [(13,0), (14,7)]:
        planes[channel, :] = bool(rights & chess.BB_SQUARES[chess.square(file,rank)])
    legal = sorted(legal, key=lambda m:m.uci())
    actions = np.asarray([(canon(m.from_square),canon(m.to_square),PROMOTIONS.index(m.promotion))
                          for m in legal],dtype=np.int64)
    features = planes.reshape(CHANNELS,8,8)
    features.setflags(write=False); actions.setflags(write=False)
    return View(features, actions, tuple(m.uci() for m in legal), private_fen, view)


class Stream:
    """History establishes legal actions/rights; the network has no recurrent state."""
    def __init__(self, side: bool):
        self.side = side
        self.tracker = ObservationTracker(side)
        self.ply = 0
        self.awaiting_action = False
        self.last = None

    def observe(self, view: str):
        if self.awaiting_action:
            raise ValueError('Own action must be recorded before the next observation')
        self.tracker.observe(view)
        own = (self.ply % 2 == 0) == self.side
        self.ply += 1
        if not own:
            self.last = None
            return None
        board, moves = candidates(view,self.side,self.tracker.rights,self.tracker.previous)
        # No hidden pieces or hidden counters are filled in. The native fixed
        # baseline consumes this visible-only board; it is not a belief world.
        self.last = encode(view,self.side,self.tracker.rights,moves,board.fen(en_passant='fen'))
        self.awaiting_action = True
        return self.last

    def record(self, move: str):
        if not self.awaiting_action or self.last is None or move not in self.last.moves:
            raise ValueError('Unexpected or privately illegal own action')
        self.tracker.record_move(chess.Move.from_uci(move))
        self.awaiting_action = False


def batch(views):
    if not views:
        raise ValueError('Empty inference batch')
    n = max(len(v.moves) for v in views)
    features = np.stack([v.features for v in views]).astype(np.float32)
    actions = np.zeros((len(views),n,3),dtype=np.int64)
    mask = np.zeros((len(views),n),dtype=np.bool_)
    for i, view in enumerate(views):
        actions[i,:len(view.moves)] = view.actions
        mask[i,:len(view.moves)] = True
    return features, actions, mask
