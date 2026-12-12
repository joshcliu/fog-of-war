"""Offline action values from the submitted launcher, isolated from the referee."""
import argparse
import hashlib
import importlib.util
import json
import math
import runpy
import sys
import time
from pathlib import Path
from unittest.mock import patch


def inspect(adapter, transcript, multiplier, slots, log):
    import chess
    import fow_bounded
    parser = argparse.ArgumentParser()
    for flag in ("bounded", "king-guard", "deadline-contract"):
        parser.add_argument("--" + flag, action="store_true", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--stockfish", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    args = parser.parse_args()
    side = transcript["side"] == "white"
    limiter = Path(__file__).resolve().parents[1] / "continual_search/startup_admission.py"
    spec = importlib.util.spec_from_file_location("startup_admission", limiter)
    admission = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(admission)
    with admission.startup_slot(slots, 2, log, f"private-{multiplier}x"):
        adapter.configure(args.stockfish)
        c = adapter.Controller(side, args.seed)
    try:
        end = time.monotonic() + 120
        seen = set()
        for ply, view in enumerate(transcript["observations"]):
            key = str(ply - 1)
            if key in transcript["ownMoves"]:
                assert (ply - 1) % 2 == int(not side)
                c.own = chess.Move.from_uci(transcript["ownMoves"][key])
                assert c.own in c.history.legal_moves()
                seen.add(key)
            c.accept([view])
            c.enum.advance(end)
            if not c.enum.native.finished():
                return dict(status="restore timeout", ply=ply)
        assert seen == set(transcript["ownMoves"]) and c.own is None
        assert c.history.current == transcript["observations"][-1]
        assert c.history.ply == len(transcript["observations"]) - 1
        assert c.history.ply % 2 == int(not side)
        base = dict(ply=c.history.ply, digest=c.enum.digest, worlds=c.enum.size,
                    legal=sorted(m.uci() for m in c.history.legal_moves()))
        if not c.enum.size:
            return dict(status="empty belief", **base)
        original_budget = fow_bounded.budget
        nodes = fow_bounded.MAX_TREE_NODES * multiplier
        expected = multiplier * original_budget(transcript["clock"], 2.)
        with patch.object(fow_bounded, "budget", lambda clock, inc: multiplier * original_budget(clock, inc)), patch.object(fow_bounded, "MAX_TREE_NODES", nodes):
            move, row = c.play([], transcript["clock"], 2.)
        assert abs(row["budgetSeconds"] - expected) < 1e-6
        assert row["decisionSeconds"] <= expected + .35
        assert not str(row["error"] or "").startswith("search integrity:")
        assert row["uci"]["hardKills"] == row["uci"]["restarts"] == 0
        guard = row.get("kingGuard") or {}
        values = guard.get("values", {}) if guard.get("completed") else {}
        if values:
            assert guard["digest"] == base["digest"] and guard["endpoint"] == row["endpoint"]
            assert set(values) <= set(base["legal"]) and all(math.isfinite(x) for x in values.values())
        return dict(status="searched", **base, multiplier=multiplier, maxTreeNodes=nodes,
                    budget=expected, seconds=row["decisionSeconds"], nodes=row["treeNodes"],
                    iterations=row["iterations"], move=move.uci(), source=row["source"],
                    interrupted=row["searchInterrupted"], guardComplete=bool(guard.get("completed")),
                    values=values, roots=row["roots"], uci=row["uci"], error=row["error"])
    finally:
        c.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("payload", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("seed", type=int)
    parser.add_argument("multiplier", type=int, choices=(1, 4))
    parser.add_argument("slots", type=Path)
    args = parser.parse_args()
    root, output = args.payload.resolve(), args.output.resolve()
    raw = args.private.read_bytes()
    transcript = json.loads(raw)
    assert set(transcript) == {"observations", "ownMoves", "side", "clock"}
    sys.path[:0] = [str(root), str(root / "correctness/source/src"), str(root / "runtime/site-packages")]
    from benchmarks.misty_deadline_contract import adapter

    def session():
        row = inspect(adapter, transcript, args.multiplier, args.slots, output.parent / "startup.jsonl")
        row.update(seed=args.seed, transcriptSha256=hashlib.sha256(raw).hexdigest())
        with output.open("x") as f:
            json.dump(row, f, allow_nan=False)

    adapter.main = session
    sys.argv = [str(root / "launch.py"), "--seed", str(args.seed), "--metrics", str(output.with_suffix(".metrics.jsonl"))]
    runpy.run_path(str(root / "launch.py"), run_name="__main__")


if __name__ == "__main__":
    main()
