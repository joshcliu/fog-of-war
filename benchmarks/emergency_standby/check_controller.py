"""Exercise the prepared controller with a normal decision and a forced empty update."""
import argparse
from collections import deque
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch


def run(bundle, native, stockfish):
    root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(p) for p in (bundle, bundle/"correctness/source/src", native, bundle/"vendor/mit-starter")]
    import chess
    from benchmarks.emergency_standby.policy import prepare
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure

    assert Path(adapter.__file__).resolve().is_relative_to(bundle)
    configure(stockfish, enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE="1", FOW_EQ_CF_REACH="1")
    frames = json.loads((root/"results/arena-goal-2026-11-11/replays/8nuyq4pi.json").read_text())["frames"]
    seed = 117631901
    bot = Controller(True, seed, catastrophe_shortcircuit=True)
    # Linux memory telemetry is the only /proc value read in this turn path.
    read_text = Path.read_text

    def local_read(path, *args, **kwargs):
        if sys.platform == "darwin" and str(path) == "/proc/self/statm":
            return "0"
        return read_text(path, *args, **kwargs)

    try:
        with patch.object(Path, "read_text", local_read):
            move, row = bot.play([frames[0]["white"]], 180, 2, fixed_iterations=3)
            assert row["source"] in ("book", "search", "search_checkpoint") and not row["standby"]["used"]
            normal = dict(source=row["source"], move=move.uci())
            bot.standby_recent.clear()
            for ply in range(1, 52):
                if ply % 2:
                    bot.own = chess.Move.from_uci(frames[ply]["move"])
                    bot.standby_recent.append(bot.own.uci())
                bot.accept([frames[ply]["white"]])

            def no_work(end):
                return adapter.LedgerEnumerator.advance(bot.enum, time.monotonic())

            with patch.object(bot.enum, "advance", no_work):
                move, row = bot.play([frames[52]["white"]], 138, 2)
            assert row["currentWorlds"] == 0 and row["source"] == "emergency"
            assert move.uci() == "h1g1" and bot.own == move and row["standby"]["used"]
            menu = bot.history.legal_moves()
            expired = [prepare(bot.history, menu, deque(), s, 0) for s in range(32)]
            assert all(m in menu and log["mode"] == "random-deadline" for m, log in expired)
            assert len({m for m, _ in expired}) > 1 and expired[0] == prepare(bot.history, menu, (), 0, 0)
            return dict(normal=normal, forcedEmpty=row["standby"], expiredSeeds=len(expired))
    finally:
        bot.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "native", "stockfish", "result"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = run(args.bundle.resolve(), args.native.resolve(), args.stockfish.resolve())
    with args.result.open("x") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(report)
