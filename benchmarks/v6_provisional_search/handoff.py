"""Reference arbiter for a two-core turn. The supervisor owns this object and its clock."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    number: int
    history_digest: str


@dataclass(frozen=True)
class Decision:
    source: str
    move: str


class Handoff:
    def __init__(self, turn, deadline, legal_moves, standby):
        self.turn = turn
        self.deadline = deadline
        self.legal_moves = frozenset(legal_moves)
        if standby not in self.legal_moves:
            raise ValueError("standby must already be a legal move")
        self.pending = Decision("standby", standby)
        self.committed = None

    def receive(self, turn, source, move, received_at):
        """Offer a complete, parsed reply at the supervisor's local monotonic time."""
        if source not in ("full", "provisional"):
            raise ValueError("unknown worker")
        if (self.committed is not None or received_at >= self.deadline or
                turn != self.turn or move not in self.legal_moves):
            return False
        if source == "full":
            self.committed = Decision(source, move)
        elif self.pending.source == "standby":
            self.pending = Decision(source, move)
        else:
            return False
        return True

    def tick(self, now):
        """Return the committed move as soon as it is ready, or None while waiting."""
        if self.committed is None and now >= self.deadline:
            self.committed = self.pending
        return self.committed

