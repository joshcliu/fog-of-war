"""Bounded resampling from earlier beliefs, conditioned on the entire suffix.

No guessed current boards: each recovered position descends from a previously
consistent checkpoint through every recorded own move and private observation.
This restores consistency, not a guarantee of retaining the true hidden board.
"""
import time

import chess
from reference.belief import BeliefLimit


class Recovery:
    def __init__(self, belief, rng, checkpoints=2):
        self.belief, self.rng = belief, rng
        self.limit = checkpoints
        self.operations = []
        self.checkpoints = []
        self.attempts = self.successes = 0
        self.last_attempts = 0

    def record(self, kind, value):
        self.operations.append((kind, value))

    def save(self, cursor=None):
        if not self.limit:
            return
        cursor = len(self.operations) if cursor is None else cursor
        if any(position == cursor for position, _ in self.checkpoints):
            return
        # Keep the earliest broad checkpoint and the most recent one. The
        # recent checkpoint may already have lost the ultimately needed branch.
        if len(self.checkpoints) == self.limit:
            _, old = self.checkpoints.pop(-1)
            old.close()
        self.checkpoints.append((cursor, self.belief.clone()))

    def recover(self, deadline, retained, max_attempts=4):
        self.last_attempts = 0
        if not self.checkpoints:
            return False
        choices = list(reversed(self.checkpoints))
        for attempt in range(max_attempts):
            if deadline - time.perf_counter() <= .005:
                break
            cursor, checkpoint = choices[attempt % len(choices)]
            trial = checkpoint.clone(retained, self.rng)
            self.attempts += 1
            self.last_attempts += 1
            try:
                for kind, value in self.operations[cursor:]:
                    remaining = deadline - time.perf_counter()
                    if remaining <= .002:
                        raise TimeoutError('Recovery deadline')
                    if kind == 'move':
                        trial.record_move(chess.Move.from_uci(value))
                    else:
                        try:
                            trial.observe(value, seconds=remaining)
                        except BeliefLimit:
                            trial.retain_sample(retained, self.rng)
                            trial.observe(value, seconds=max(.001, deadline-time.perf_counter()))
                self.belief.adopt(trial)
                self.successes += 1
                return True
            except (BeliefLimit, TimeoutError):
                pass
            except RuntimeError as error:
                if str(error) != 'Native belief: empty':
                    raise
            finally:
                trial.close()
        return False

    def close(self):
        for _, checkpoint in self.checkpoints:
            checkpoint.close()
        self.checkpoints.clear()
