"""Opt-in, one-decision intervention on the frozen Fogitos controller."""
import argparse
import math
import os
from pathlib import Path
import runpy
import sys
import time


def safer_candidate(row):
    """Use only this seat's completed search and current independent risk scan."""
    guard = row.get("kingGuard")
    if (row["ply"] < 8 or row["source"] != "search" or row["error"] is not None
            or not guard or not guard.get("completed")
            or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"])):
        return None
    move = row["move"]
    worlds, counts, values = guard["worlds"], guard["counts"], guard["values"]
    support, risk = counts.get(move, (0, 0))
    if worlds <= 0 or support != worlds or risk <= 0 or not math.isfinite(values.get(move, math.nan)):
        return None
    eligible = (action for action, (seen, danger) in counts.items()
                if seen == worlds and danger < risk and math.isfinite(values.get(action, math.nan)))
    return min(eligible, key=lambda action: (-values[action], counts[action][1], action), default=None)


def with_survival_choice(parent):
    class SurvivalController(parent):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.survival_choice_spent = False

        def play(self, observations, clock, increment, fixed_iterations=None):
            start = time.monotonic()
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if move is None or self.survival_choice_spent:
                return move, row
            key = safer_candidate(row)
            if key is None:
                return move, row
            # An unavailable first intervention must never migrate to a later position.
            self.survival_choice_spent = True
            note = row["survivalChoice"] = dict(original=move.uci(), alternative=key, applied=False)
            deadline = start + min(clock, row["budgetSeconds"]) - .010
            if time.monotonic() >= deadline:
                note["reason"] = "clock reserve"
                return move, row
            legal = {action.uci(): action for action in self.history.legal_moves()}
            snapshot = self.enum.snapshot
            if (key not in legal or self.own != move or self.decision != (snapshot, move.uci())
                    or (snapshot.endpoint, snapshot.digest) != (row["endpoint"], row["digest"])):
                note["reason"] = "private commit mismatch"
                return move, row
            if time.monotonic() >= deadline:
                note["reason"] = "clock reserve"
                return move, row
            # The next private observation records self.own, so update it with the
            # published move and its endpoint together, before returning to the protocol.
            chosen = legal[key]
            self.own = chosen
            self.decision = (snapshot, key)
            row["move"] = key
            note["applied"] = True
            note["reason"] = "first complete lower-risk choice"
            row["decisionSeconds"] = time.monotonic() - start
            return chosen, row

    return SurvivalController


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--first-safer-choice", action="store_true")
    args, passthrough = parser.parse_known_args()
    payload = args.payload.resolve(strict=True)
    launch = str(payload / "launch.py")
    if not args.first_safer_choice:
        os.execv(sys.executable, [sys.executable, "-I", "-S", "-B", launch, *passthrough])
    sys.path.insert(0, str(payload))
    import arena_logging
    install = arena_logging.install

    def install_with_choice(*args, **kwargs):
        from benchmarks.misty_catastrophe_shortcircuit import policy
        policy.Controller = with_survival_choice(policy.Controller)
        return install(*args, **kwargs)

    arena_logging.install = install_with_choice
    sys.argv = [launch, *passthrough]
    runpy.run_path(launch, run_name="__main__")


if __name__ == "__main__":
    main()
