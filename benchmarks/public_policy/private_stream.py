"""Public-teacher inputs reconstructed solely from one player's wire history."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import chess
from uniform_random import ObservationTracker, candidates

FEATURES = {'side', 'view', 'previousView', 'memory', 'ages', 'rights', 'ep',
            'lastOwnMove', 'clock', 'ply', 'legal'}


class Stream:
    def __init__(self, side):
        assert side in ('white', 'black')
        self.side = side
        self.tracker = ObservationTracker(side == 'white')
        self.ply = 0
        self.memory = list('?' * 64)
        self.last_seen = [-1] * 64
        self.last_move = None
        self.pending = None

    def observe(self, view, clock):
        import math
        assert self.pending is None, 'Missing own action'
        assert math.isfinite(clock) and clock > 0
        self.tracker.observe(view)
        for square, symbol in enumerate(view):
            if symbol != '?':
                self.memory[square] = symbol
                self.last_seen[square] = self.ply
        own = (self.ply % 2 == 0) == (self.side == 'white')
        result = None
        if own:
            board, moves = candidates(view, self.side == 'white', self.tracker.rights,
                                      self.tracker.previous)
            legal = sorted(move.uci() for move in moves)
            assert legal and len(legal) == len(set(legal))
            result = dict(side=self.side, view=view, previousView=self.tracker.previous,
                          memory=''.join(self.memory),
                          ages=[self.ply-t if t >= 0 else self.ply+1 for t in self.last_seen],
                          rights=self.tracker.rights, ep=board.ep_square,
                          lastOwnMove=self.last_move, clock=float(clock), ply=self.ply, legal=legal)
            assert set(result) == FEATURES
            self.pending = set(legal)
        self.ply += 1
        return result

    def record(self, action):
        assert self.pending is not None and action in self.pending, 'Invalid own action'
        self.tracker.record_move(chess.Move.from_uci(action))
        self.last_move = action
        self.pending = None


def export_actor(replay, side, stop_ply=None):
    """Global record access is confined to this explicit wire-input adapter.

    Opponent physical moves are never inspected. A move from the following
    frame is read only when it is this actor's own action, after its features.
    """
    stream = Stream(side); rows = []; actor = 0 if side == 'white' else 1
    frames = replay['frames']
    for ply, frame in enumerate(frames[:-1]):
        if stop_ply is not None and ply > stop_ply: break
        feature = stream.observe(frame[side], frame['clocks'][actor])
        if feature is not None:
            action = frames[ply+1]['move']
            rows.append(dict(features=feature, target=action))
            stream.record(action)
    return rows
