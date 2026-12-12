"""Fit a small opening book on one fixed cohort and measure additional decision coverage."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.checkpoint_rollouts.before_fog import safety
from benchmarks.checkpoint_rollouts.before_fog_policy import pick
from benchmarks.checkpoint_rollouts.opening_coverage import CHECK, TRAIN, table_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def openings(study):
    folder = ROOT / "results" / study
    for game in read(folder / "protocol.json")["games"]:
        if game["stage"] != "population":
            continue
        d = folder / game["id"] / "game"
        assert read(d / "audit.json")["passed"]
        frames = read(d / "replay.json")["frames"]
        with (d / "candidate.jsonl").open() as handle:
            for row in map(json.loads, handle):
                if row["ply"] >= 12:
                    break
                fen = table_key(row)
                if fen:
                    yield fen, game["id"], row, frames[row["ply"]][game["color"]]


def main():
    protocol = ROOT / "benchmarks/plans/before-fog-book-coverage-diagnostic.json"
    training = defaultdict(set)
    for fen, game, _, _ in openings(TRAIN):
        training[fen].add(game)
    tables = {}
    for fen, games in sorted(training.items()):
        if len(games) < 3:
            continue
        board = FowBoard(fen)
        tables[fen] = dict(fen=fen, view=observation(board, board.turn), trainingGames=len(games),
                           bounds={m.uci(): safety(board, m.uci()) for m in fow_moves(board)})
    current = read(ROOT / "results/local-before-fog-opening-table.json")
    if current["fen"] in tables:
        assert tables[current["fen"]]["bounds"] == current["bounds"]
    events = []
    matches = Counter()
    for study in CHECK:
        for fen, game, row, view in openings(study):
            table = tables.get(fen)
            if table is None:
                continue
            original = (row.get("kingEscape") or {}).get("original", row["move"])
            assert view == table["view"] and FowBoard(fen).ply() == row["ply"]
            guard = row["kingGuard"]
            values = guard["values"]
            eligible = [m for m in table["bounds"] if m != original
                        and guard["counts"].get(m) == [1, 0]
                        and math.isfinite(values.get(m, math.nan))
                        and values[m] >= values[original] - .08]
            options = [original, *sorted(eligible, key=lambda m: (-values[m], m))[:2]]
            best = max(options, key=lambda m: table["bounds"][m]["lo"])
            gain = table["bounds"][best]["lo"] - table["bounds"][original]["hi"]
            note = dict(original=original, alternative=best, options=options, certifiedGain=gain,
                        recommended=gain >= .2, applied=False)
            if fen == current["fen"]:
                assert note == pick(dict(row, move=original), view, set(table["bounds"]), current)
            matches[fen] += 1
            if note["recommended"]:
                events.append(dict(study=study,game=game,ply=row["ply"],fen=fen,**note))
    extra = [e for e in events if e["fen"] != current["fen"]]
    positions = len({e["fen"] for e in extra})
    games = len({(e["study"],e["game"]) for e in extra})
    report = dict(protocolSha=sha(protocol), tables=tables, matches=matches, events=events,
                  additionalPositions=positions, additionalGames=games, passed=positions>=2 and games>=3)
    save(ROOT / "results/before-fog-opening-book-diagnostic.json", report)
    print(json.dumps(dict(trainingPositions=len(tables),matches=sum(matches.values()),events=len(events),
                          additionalPositions=positions, additionalGames=games, passed=report["passed"])))


if __name__ == "__main__":
    with compute_slot("evaluate private exact opening tables trained on disjoint games"):
        main()
