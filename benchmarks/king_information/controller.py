"""Once per game, spend bounded time comparing the observations from two safe moves."""
from time import monotonic


def install(enabled=True):
    from benchmarks.misty_catastrophe_shortcircuit import policy as native
    from king_information_policy import compare, native_pair, should_switch

    parent = native.Controller

    class KingInformationController(parent):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.information_used = False
            self.information_reserve = 0.

        def play(self, observations, clock, increment, fixed_iterations=None):
            import fow_bounded

            started = monotonic()
            allowance = min(clock, fow_bounded.budget(clock, increment))
            active = (enabled and not self.information_used and fixed_iterations is None
                      and self.history.ply + len(observations) >= 24 and allowance >= 1.)
            self.information_reserve = min(.050, .05 * allowance) if active else 0.
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if not active or move is None:
                return move, row
            pair = native_pair(row)
            snap = self.enum.snapshot
            if (pair is None or snap is None or self.own != move or pair[0] != move.uci()
                    or self.decision != (snap, pair[0])
                    or (snap.endpoint, snap.digest) != (row["endpoint"], row["digest"])):
                return move, row
            stop = min(started + allowance - .018, monotonic() + self.information_reserve)
            legal = {action.uci():action for action in self.history.legal_moves()}
            measurement = compare(row["roots"], self.history.current, set(legal), pair, deadline=stop)
            published = should_switch(measurement) and monotonic() <= stop
            if published:
                move = self.own = legal[pair[1]]
                self.decision = (snap, pair[1])
                self.information_used = True
                row["move"] = pair[1]
            row["kingInformation"] = dict(actions=list(pair), measurement=measurement, applied=published,
                                          endpoint=snap.endpoint, digest=snap.digest)
            row["decisionSeconds"] = monotonic() - started
            return move, row

    native.Controller = KingInformationController
