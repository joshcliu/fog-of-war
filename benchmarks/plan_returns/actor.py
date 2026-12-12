"""Four private follow-up decisions, served through the frozen Fogitos RPC interface."""
import argparse
import importlib.util
from pathlib import Path
import runpy
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def controller(parent, args):
    from research.four_turn_private_policy import FourTurnPolicy
    from research.full_menu_player import Player
    from research.private_action_returns import History
    from research.search_supported_plans import propose

    class PlanController(parent):
        def __init__(self, side, seed, *rest, **options):
            super().__init__(side, seed, *rest, **options)
            self.private = History(side)
            self.encoder = Player(args.encoder)
            self.plans = FourTurnPolicy(args.experts)

        def accept(self, observations):
            for view in observations:
                if self.private.ply >= 0 and (self.private.ply % 2 == 0) == self.side:
                    self.private.tracker.record_move(self.own)
                self.private.observe(view)
                super().accept([view])
                assert self.history.ply == self.private.ply

        def play(self, observations, clock, increment, fixed_iterations=None):
            start = time.monotonic()
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if move is None or self.history.ply - args.origin not in (2, 4, 6, 8):
                return move, row
            native = move.uci()
            note = row["planReturn"] = dict(option=args.option, original=native,
                                            proposed=native, applied=False, candidates=[native])
            deadline = start + min(clock, row["budgetSeconds"]) - .010
            snapshot = self.enum.snapshot
            if time.monotonic() >= deadline:
                note["reason"] = "clock reserve"
            elif self.own != move or self.decision != (snapshot, native):
                note["reason"] = "no matching native commit"
            elif (snapshot.endpoint, snapshot.digest) != (row["endpoint"], row["digest"]):
                note["reason"] = "no current snapshot"
            else:
                moves = sorted(self.history.legal_moves(), key=lambda m: m.uci())
                assert self.private.tracker.current == self.history.current
                key, choices = propose(row, self.private, moves, self.encoder, self.plans, args.option)
                note.update(candidates=choices, proposed=key)
                if key == native:
                    note["reason"] = "native retained"
                elif time.monotonic() >= deadline:
                    note["reason"] = "clock reserve"
                else:
                    move = next(m for m in moves if m.uci() == key)
                    self.own = move
                    self.decision = (snapshot, key)
                    row["move"] = key
                    note.update(applied=True, reason="selected plan")
            row["decisionSeconds"] = time.monotonic() - start
            return move, row

    return PlanController


def main():
    parser = argparse.ArgumentParser()
    for key in ("payload", "encoder", "experts", "metrics"):
        parser.add_argument("--"+key, type=Path, required=True)
    for key in ("seed", "origin", "option"):
        parser.add_argument("--"+key, type=int, required=True)
    args = parser.parse_args()
    assert 0 <= args.option < 8 and args.origin >= 0
    payload = args.payload.resolve()
    sys.path[:0] = [str(payload), str(payload/"correctness/source/src"), str(payload/"runtime/site-packages")]
    sys.path.extend([str(ROOT), str(ROOT/"vendor/mit-starter")])
    spec = importlib.util.spec_from_file_location("frozen_rpc", ROOT/"benchmarks/continuation_value/actor_v3.py")
    rpc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rpc)
    from benchmarks.misty_deadline_contract import adapter

    import arena_logging
    native_install = arena_logging.install

    def install(*params, **options):
        result = native_install(*params, **options)
        from benchmarks.misty_catastrophe_shortcircuit import policy
        policy.Controller = controller(policy.Controller, args)
        return result

    arena_logging.install = install
    adapter.main = lambda: rpc.serve(adapter)
    sys.argv = [str(payload/"launch.py"), "--seed", str(args.seed), "--metrics", str(args.metrics)]
    runpy.run_path(sys.argv[0], run_name="__main__")


if __name__ == "__main__":
    main()
