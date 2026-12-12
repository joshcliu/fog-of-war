"""Measure which knight forks an acting player could identify before moving."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, position_key, outcome
from benchmarks.public_policy.private_stream import Stream
from benchmarks.scouting_value.study import read, save, checksum
from benchmarks.compute_slot import compute_slot

PLAN = ROOT / "benchmarks/plans/local-knight-fork-visibility-2026-11-15-v1.json"


def targets(view, side, landing):
    pieces = "krq" if side == "white" else "KRQ"
    return [chess.square_name(square) for square in chess.scan_forward(chess.BB_KNIGHT_ATTACKS[landing])
            if view[square] in pieces]


def collect(game):
    data = read(ROOT / game["path"])
    side = game["side"]
    seat = int(side == "black")
    stream = Stream(side)
    turns = []
    frames = data["frames"]
    for i, (current, following) in enumerate(zip(frames, frames[1:])):
        own = stream.observe(current[side], current["clocks"][seat])
        if own is None:
            continue
        options = {}
        for name in own["legal"]:
            m = chess.Move.from_uci(name)
            if own["view"][m.from_square].lower() == "n":
                options[name] = targets(own["view"], side, m.to_square)
        turns.append(dict(ply=i, native=following["move"], knights=options))
        stream.record(following["move"])
    return dict(game=game, turns=turns)


def assess(entry):
    game = entry["game"]
    data = read(ROOT / game["path"])
    by_ply = {r["ply"]: r for r in entry["turns"]}
    side = game["side"]
    b = FowBoard()
    reps = Counter({position_key(b): 1})
    result = Counter()
    examples = []
    for i, (frame, following) in enumerate(zip(data["frames"], data["frames"][1:])):
        if i in by_ply:
            r = by_ply[i]
            assert frame[side] == observation(b, b.turn) and frame["board"] == ''.join(
                b.piece_at(s).symbol() if b.piece_at(s) else '-' for s in range(64))
            result["turns"] += 1
            eligible = {}
            for name, visible in r["knights"].items():
                move = chess.Move.from_uci(name)
                actual = targets(frame["board"], side, move.to_square)
                assert set(visible).issubset(actual)
                if len(actual) < 2:
                    continue
                assert move in fow_moves(b)
                b.push(move)
                k = position_key(b)
                reps[k] += 1
                end = outcome(b, reps)
                can_take = False
                if end is None:
                    for reply in fow_moves(b):
                        if reply.to_square != move.to_square:
                            continue
                        b.push(reply)
                        reply_key = position_key(b)
                        reps[reply_key] += 1
                        after = outcome(b, reps)
                        reps[reply_key] -= 1
                        b.pop()
                        if after is None or after[0] != ("1-0" if side == "white" else "0-1"):
                            can_take = True
                            break
                reps[k] -= 1
                b.pop()
                if end is None and not can_take:
                    eligible[name] = dict(visible=visible, actual=actual)
            if eligible:
                shown = [m for m, v in eligible.items() if len(v["visible"]) >= 2]
                result["available"] += 1
                result["visible"] += bool(shown)
                result["nativeTook"] += r["native"] in eligible
                result["missedVisible"] += bool(shown) and r["native"] not in eligible
                result["missedHiddenOnly"] += not shown and r["native"] not in eligible
                examples.append(dict(ply=i, native=r["native"], eligible=eligible))
        b.push_uci(following["move"])
        reps[position_key(b)] += 1
    return dict(game=game, counts=result, examples=examples)


def main():
    p = read(PLAN)
    for path, h in p["pins"].items():
        assert checksum(ROOT / path) == h, path
    games = [g for g in read(ROOT / p["census"])["games"] if g["group"] == "linux"]
    out = ROOT / p["output"]
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", p)
    with ProcessPoolExecutor(4) as workers:
        save(out / "private.json", list(workers.map(collect, games, chunksize=2)))
        rows = list(workers.map(assess, read(out / "private.json"), chunksize=2))
    save(out / "positions.json", rows)
    groups = {}
    for cohort in sorted({Path(g["path"]).parts[1] for g in games}):
        cell = [r for r in rows if Path(r["game"]["path"]).parts[1] == cohort]
        counts = sum((Counter(r["counts"]) for r in cell), Counter())
        seeds = {k: len({int(r["game"]["id"].split("-")[-2]) for r in cell if r["counts"].get(k,0)})
                 for k in ("available", "missedVisible", "missedHiddenOnly")}
        groups[cohort] = dict(games=len(cell), totals=dict(counts), independentSeeds=seeds)
    summary = dict(groups=groups,
                   visibleSupply=all(c["independentSeeds"]["missedVisible"] >= 6 for c in groups.values()),
                   hiddenSupply=all(c["independentSeeds"]["missedHiddenOnly"] >= 12 for c in groups.values()))
    save(out / "result.json", summary)
    print(summary)


if __name__ == "__main__":
    with compute_slot("knight forks known before committing the move"):
        main()
