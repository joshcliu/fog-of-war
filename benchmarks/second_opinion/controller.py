"""Optional second independent search on a completed current belief, within one turn clock."""
from contextlib import contextmanager
import time
from opinion_selection import decide


@contextmanager
def remaining_budget(runtime, deadline):
    original = runtime.budget
    runtime.budget = lambda *_: max(0., deadline - time.monotonic() - .12)
    try:
        yield
    finally:
        runtime.budget = original


def install():
    from benchmarks.misty_catastrophe_shortcircuit import policy
    primary = policy.Controller

    class TwoSearchController(primary):
        def __init__(self, side, seed, stage=None, catastrophe_shortcircuit=False):
            super().__init__(side, seed, stage, catastrophe_shortcircuit)
            # Each Stockfish process and RNG is independent; only the primary owns observations.
            try:
                self.advisor = primary(side, seed, catastrophe_shortcircuit=catastrophe_shortcircuit)
            except BaseException:
                super().close()
                raise
            self.advisor.strategy._engine.rng.seed(seed + 1_000_000)
            self.advisor.enum = self.enum
            self.advisor.strategy._engine.enumerator = self.enum
            self.advisor.history = self.history
            self.advisor.strategy._observation_history_events = self.strategy._observation_history_events

        def close(self):
            try:
                self.advisor.close()
            finally:
                super().close()

        def play(self, observations, clock, increment, fixed_iterations=None):
            import fow_bounded as runtime
            start = time.monotonic()
            deadline = start + runtime.budget(clock, increment)
            first, row = super().play(observations, clock, increment, fixed_iterations)
            if first is None:
                return first, row
            used = time.monotonic() - start
            info = dict(first=first.uci(), firstSeconds=used, attempted=False, switched=False)
            row["secondOpinion"] = info
            if (row["source"] != "search" or row["error"] or not row["enumerationComplete"]
                    or not 65 <= row["currentWorlds"] <= 12000 or clock <= 45 or row["ply"] < 16
                    or deadline - time.monotonic() < used + .25):
                return first, row
            # Strategy only reads the player's observation event list. No second append or belief advance
            # is needed to interpret the transcript. The immutable published snapshot is verified below.
            advisor = self.advisor
            a, b = self.strategy._engine, advisor.strategy._engine
            b._observed_plies = getattr(a, "_observed_plies", 0)
            b._prev_played_action_key = a._prev_played_action_key
            b._prev_root_ids = None
            advisor.strategy._ply_seen = self.strategy._ply_seen
            before = self.enum.snapshot
            assert advisor.enum is self.enum and self.enum.native.finished()
            assert advisor.history is self.history and advisor.strategy._observation_history_events is self.strategy._observation_history_events
            info["attempted"] = True
            with remaining_budget(runtime, deadline):
                other, second = advisor.play([], clock, increment, fixed_iterations)
            self.enum.validate(before)
            if other not in self.history.legal_moves():
                raise ValueError("Advisor proposed illegal action")
            info.update(other=other.uci(), secondSeconds=second["decisionSeconds"], source=second["source"],
                        error=second["error"], roots=second["roots"], iterations=second["iterations"],
                        restarts=second["uci"]["restarts"], hardKills=second["uci"]["hardKills"])
            healthy = (second["source"] == "search" and second["error"] is None and not info["restarts"]
                       and not info["hardKills"] and time.monotonic() < deadline)
            info["usable"] = healthy
            chosen = first
            if healthy:
                decision = decide(first.uci(), other.uci(), [row["kingGuard"], second["kingGuard"]])
                info.update(decision=decision, switched=decision["move"] != first.uci())
                if info["switched"]:
                    chosen = other
            self.own = chosen
            self.decision = (self.enum.snapshot, chosen.uci())
            row.update(move=chosen.uci(), decisionSeconds=time.monotonic()-start)
            return chosen, row

    policy.Controller = TwoSearchController
