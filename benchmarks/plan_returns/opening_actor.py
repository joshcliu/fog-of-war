"""Run the frozen Linux release with an optional private opening-policy table."""
import argparse
import importlib.util
import json
from pathlib import Path
import runpy
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def controller(parent, table, history_type):
    class OpeningController(parent):
        def __init__(self, side, seed, *args, **kwargs):
            super().__init__(side, seed, *args, **kwargs)
            self.opening = history_type(side)

        def accept(self, observations):
            for text in observations:
                self.opening.observe(text)
                super().accept([text])
                assert self.opening.ply == self.history.ply

        def play(self, observations, clock, increment, fixed_iterations=None):
            start = time.monotonic()
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if move is None or self.opening.ply >= 16:
                return move, row
            original = move.uci()
            key = self.opening.key()
            proposed = table.get(key, {}).get("move")
            note = row["privateOpening"] = dict(key=key, original=original, proposed=proposed, applied=False)
            if proposed is None:
                note["reason"] = "uncovered history"
            elif proposed == original:
                note["reason"] = "agreement"
            elif row["source"] not in ("book", "search") or self.own != move or self.decision != (self.enum.snapshot,original):
                note["reason"] = "incomplete native commit"
            elif self.enum.snapshot.endpoint != row["endpoint"] or self.enum.snapshot.digest != row["digest"]:
                note["reason"] = "old snapshot"
            elif (row.get("kingGuard") or {}).get("changed"):
                note["reason"] = "native king guard"
            elif self.history.current[move.to_square] == ("k" if self.side else "K"):
                note["reason"] = "captures opposing king"
            elif time.monotonic() - start >= min(clock, row["budgetSeconds"]) - .010:
                note["reason"] = "clock reserve"
            else:
                legal = {m.uci():m for m in self.history.legal_moves()}
                if proposed not in legal:
                    raise ValueError("Learned opening choice outside private legal set")
                move = legal[proposed]
                self.own = move
                self.decision = self.enum.snapshot, proposed
                row["move"] = proposed
                note.update(applied=True,reason="private opening")
            self.opening.own_move(move.uci())
            row["decisionSeconds"] = time.monotonic() - start
            return move, row
    return OpeningController


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--table", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    args = parser.parse_args()
    payload = args.payload.resolve()
    table = json.loads(args.table.read_text())
    spec = importlib.util.spec_from_file_location("private_opening", ROOT/"research/private_opening.py")
    private = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(private)
    sys.path[:0] = [str(payload),str(payload/"correctness/source/src"),str(payload/"runtime/site-packages")]
    import arena_logging
    original = arena_logging.install

    def install(*params, **kwargs):
        from benchmarks.misty_catastrophe_shortcircuit import policy
        policy.Controller = controller(policy.Controller, table, private.OpeningHistory)
        return original(*params, **kwargs)

    arena_logging.install = install
    sys.argv = [str(payload/"launch.py"), "--seed", str(args.seed), "--metrics", str(args.metrics.resolve())]
    runpy.run_path(sys.argv[0], run_name="__main__")


if __name__ == "__main__":
    main()
