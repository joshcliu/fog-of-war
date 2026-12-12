"""Use a privately certified attack at most once per game within spare turn time."""
from time import monotonic


def install(enabled=True):
    if not enabled:
        return
    from benchmarks.misty_catastrophe_shortcircuit import policy as native
    from hidden_attacks_detector import select
    from hidden_attacks_policy import offers, preferred

    parent = native.Controller

    class RankedAttackController(parent):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.attack_used = False

        def play(self, observations, clock, increment, fixed_iterations=None):
            started = monotonic()
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if self.attack_used or fixed_iterations is not None or move is None:
                return move, row
            if min(clock, row["budgetSeconds"]) < 1. or not offers(row):
                return move, row
            original = move.uci()
            snap = self.enum.snapshot
            if (snap is None or self.own != move or self.decision != (snap, original)
                    or (snap.endpoint, snap.digest) != (row["endpoint"], row["digest"])):
                return move, row
            begin = monotonic()
            stop = min(begin + .050, started + min(clock, row["budgetSeconds"]) - .018)
            pair = None
            status = "deadline"
            if begin < stop:
                legal = {m.uci(): m for m in self.history.legal_moves()}
                try:
                    pair, status = select(row, self.history.current, legal, stop)
                except ValueError:
                    status = "root_mismatch"
            chosen = original
            if pair is not None:
                choice = preferred(row, pair)
                if monotonic() >= stop:
                    status, pair = "deadline", None
                else:
                    chosen = choice
                    self.attack_used = True
                    move = self.own = legal[chosen]
                    self.decision = (snap, chosen)
                    row["move"] = chosen
            row["hiddenAttack"] = dict(original=original, pair=pair, chosen=chosen,
                status=status, applied=chosen != original, elapsed=monotonic()-begin,
                allowance=max(0.,stop-begin), endpoint=snap.endpoint, digest=snap.digest)
            row["decisionSeconds"] = monotonic() - started
            return move, row

    native.Controller = RankedAttackController
