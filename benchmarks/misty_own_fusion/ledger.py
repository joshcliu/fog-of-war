"""Same Python deadline controller; only opt into native deterministic fusion."""
from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator


class Enumerator(IdleBudgetEnumerator):
    def __init__(self,side,seed,initial_fens=None,capacity=262144,*,fuse_own=False):
        super().__init__(side,seed,initial_fens,capacity)
        if fuse_own:
            import chess,fow_rust
            self.native=fow_rust.BoundedBelief(initial_fens or [chess.STARTING_FEN],side,capacity,seed,True)
