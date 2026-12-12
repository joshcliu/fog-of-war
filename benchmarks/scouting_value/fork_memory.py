"""Descriptive post-hoc probe of stale sightings on already inspected knight positions."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.scouting_value.knight_forks import targets
from benchmarks.scouting_value.study import read, save
import chess

def measure(folder):
    private = read(folder / "private.json")
    labels = read(folder / "positions.json")
    results = Counter()
    for entry, actual in zip(private, labels, strict=True):
        game = entry["game"]
        assert game == actual["game"]
        recorded = {r["ply"]: r for r in entry["turns"]}
        qualifying = {e["ply"]: set(e["eligible"]) for e in actual["examples"]}
        frames = read(ROOT / game["path"])["frames"]
        side = game["side"]
        stream = Stream(side)
        for ply, (prev, nxt) in enumerate(zip(frames, frames[1:])):
            f = stream.observe(prev[side], prev["clocks"][int(side=="black")])
            if f is None:
                continue
            stream.record(nxt["move"])
            current = qualifying.get(ply, set())
            # Only use a square's most recent sighting, within four plies.
            remembered = "".join(symbol if 0 <= age <= 4 else "?" for symbol,age in zip(f["memory"],f["ages"]))
            guessed = {m for m in recorded[ply]["knights"]
                       if len(targets(remembered,side,chess.Move.from_uci(m).to_square)) >= 2}
            results["positions"] += 1
            results["predictedPositions"] += bool(guessed)
            results["actualPositions"] += bool(current)
            results["positionsWithCorrectMove"] += bool(guessed & current)
            results["predictedMoves"] += len(guessed)
            results["actualMoves"] += len(current)
            results["correctMoves"] += len(guessed & current)
    return dict(method="Post-hoc descriptive check. A legal knight jump attacks two high-value last-seen enemy pieces still remembered on their squares, age <=4 plies. Includes all turns and all false alarms.",counts=results)

if __name__=="__main__":
    with compute_slot("measure whether recent sightings explain archived knight forks"):
        folder=ROOT / "results/local-knight-fork-visibility-2026-11-15-v1"
        report=measure(folder)
        save(folder/"four-ply-memory.json",report)
        print(report)
