"""Use the pinned opening table through the release's ordinary move-policy hook."""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from policy import history_key


class OpeningPolicy:
    name = "private-opening"

    def __init__(self, controller, table):
        self.controller = controller
        self.table = table
        self.attempt = None

    def pre_move(self, view):
        controller = self.controller
        if controller.history.ply >= 8:
            return None
        if len(controller.opening_views) != controller.history.ply + 1:
            raise ValueError("Opening transcript and engine ply disagree")
        key = history_key("white" if controller.side else "black",
                          controller.opening_views, controller.opening_moves)
        if key is None:
            raise ValueError("Invalid opening transcript")
        entry = self.table.get(key)
        move = entry["move"] if entry else None
        self.attempt = dict(key=key, suggested=move)
        if move:
            return next((m for m in view.own_legal_moves if m.uci() == move), None)
        return None

    def post_move(self, view, move, solution):
        return None


def with_openings(parent, table):
    class OpeningController(parent):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.opening_views = []
            self.opening_moves = []
            self.opening_policy = OpeningPolicy(self, table)
            self.strategy._policies = [self.opening_policy, *self.strategy._policies]

        def play(self, observations, clock, increment, fixed_iterations=None):
            self.opening_policy.attempt = None
            remaining = 8 - len(self.opening_views)
            if remaining > 0:
                self.opening_views.extend(observations[:remaining])
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if row["ply"] < 8 and move is not None:
                self.opening_moves.append(move.uci())
                row["privateOpening"] = self.opening_policy.attempt
            return move, row

    return OpeningController


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--payload", required=True, type=Path)
    parser.add_argument("--book", type=Path)
    options, passthrough = parser.parse_known_args()
    payload = options.payload.resolve(strict=True)
    entry = str(payload / "launch.py")
    if options.book is None:
        os.execv(sys.executable, [sys.executable, "-I", "-S", "-B", entry, *passthrough])
    table = json.loads(options.book.read_text())
    sys.path.insert(0, str(payload))
    import arena_logging
    install = arena_logging.install

    def install_with_policy(*args, **kwargs):
        from benchmarks.misty_catastrophe_shortcircuit import policy
        policy.Controller = with_openings(policy.Controller, table)
        return install(*args, **kwargs)

    arena_logging.install = install_with_policy
    sys.argv = [entry, *passthrough]
    runpy.run_path(entry, run_name="__main__")


if __name__ == "__main__":
    main()
