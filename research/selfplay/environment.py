"""Training environment using the official referee as the rules authority.

The rules engine owns truth; actor clients receive only PrivateEvent objects.
There are no simulated wall-clock forfeits or invented move-limit draws. A rollout
boundary preserves the entire environment and both player memories for continuation.
"""
from collections import Counter

import chess

from .private import PrivateStream
from referee import FowBoard, fow_moves, observation, outcome, position_key


class Environment:
    def __init__(self):
        self._board = FowBoard()
        self._repetitions = Counter({position_key(self._board): 1})
        self._streams = {True: PrivateStream(True), False: PrivateStream(False)}
        self.moves = []
        self.terminal = None
        self.events = self._observe()

    @property
    def side_to_move(self):
        return self._board.turn

    def _observe(self):
        return {side: self._streams[side].observe(observation(self._board, side))
                for side in (True, False)}

    def step(self, uci: str):
        if self.terminal is not None:
            raise ValueError("Cannot act after terminal outcome")
        side = self._board.turn
        if uci not in self.events[side].moves:
            raise ValueError("Action outside actor-facing legal set")
        move = chess.Move.from_uci(uci)
        if move not in fow_moves(self._board):
            raise ValueError("Private legal mask disagrees with referee")
        self._streams[side].record_move(uci)
        self._board.push(move)
        self.moves.append(uci)
        self._repetitions[position_key(self._board)] += 1
        self.terminal = outcome(self._board, self._repetitions)
        if self.terminal is not None:
            result, _ = self.terminal
            white_reward = {"1-0": 1.0, "0-1": -1.0, "1/2-1/2": 0.0}[result]
            self.events = None  # The real runner ends before sending another view.
            return None, {True: white_reward, False: -white_reward}
        self.events = self._observe()
        return self.events, {True: 0.0, False: 0.0}

    def audit(self):
        """Truth for post-decision audit only; never an actor/training input."""
        return {"fen": self._board.fen(en_passant="fen"), "moves": list(self.moves),
                "terminal": self.terminal, "ply": len(self.moves)}
