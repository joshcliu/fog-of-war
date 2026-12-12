"""Exercise the frozen release and the instrumented package through the arena wire."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.instrument import build, PARENT, PARENT_SHA, OUT
from benchmarks.submission_composition.study import unpack, save, read


def qualify(plan):
    folder = ROOT / "results" / (plan["id"] + "-preflight")
    folder.mkdir()
    build()
    board = referee.FowBoard()
    view = referee.observation(board, True)
    receipts = {}
    for label, archive, digest in (("release", PARENT, PARENT_SHA), ("instrumented", OUT, plan["archiveSha256"])):
        dest = folder / label
        unpack(archive, dest, digest)
        metrics = folder / (label + ".jsonl")
        command = [str(ROOT / plan["python"]), "-I", "-S", "-B", str(dest / "launch.py"),
                   "--metrics", str(metrics), "--seed", str(plan["preflightSeed"])]
        bot = referee.Bot(command, True, 180, 2)
        try:
            bot.observe(view, 0)
            move, elapsed = bot.move(180)
        finally:
            bot.close()
        row, = map(json.loads, metrics.read_text().splitlines())
        assert row["move"] == move and chess.Move.from_uci(move) in referee.fow_moves(board)
        assert row["error"] is None and row["kingGuard"]["completed"]
        receipts[label] = {k:row[k] for k in ("move","source","policyAction","digest","endpoint","currentWorlds")}
        if label == "instrumented":
            census = row["privateKingCensus"]
            assert census["sampleSize"] == 1 and census["halfA"] == {"60":1} and census["halfB"] == {}
        else:
            assert "privateKingCensus" not in row
    assert receipts["release"] == receipts["instrumented"]
    save(folder / "qualification.json", dict(passed=True, archiveSha256=plan["archiveSha256"], receipts=receipts))


if __name__ == "__main__":
    with compute_slot("private king census package wire preflight"):
        qualify(read(Path(sys.argv[1])))
