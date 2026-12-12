"""Audit whether last turn's sampled boards can repair a current zero-risk decision."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.hidden_reply_filter import exposed
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha


PLAN = ROOT / "benchmarks/plans/local-cross-turn-danger-2026-11-14-v1.json"


def risk_bit(board, move):
    board.push(move)
    danger = exposed(board)
    board.pop()
    return int(danger)


def native_menu(row, legal):
    if row["source"] != "search" or row["error"] is not None:
        return "nonsearch", {}
    guard = row.get("kingGuard") or {}
    if not guard.get("completed") or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"]):
        return "incomplete", {}
    move = row["move"]
    size = guard["worlds"]
    count, hits = guard["counts"].get(move, (0, 0))
    if not size or count != size:
        return "incomplete", {}
    if hits:
        return "positive", {}
    values = guard["values"]
    if not math.isfinite(values.get(move, math.nan)):
        return "no value", {}
    alternatives = {m: values[m] for m in legal if m != move and
                    tuple(guard["counts"].get(m, (0, 0))) == (size, 0) and
                    math.isfinite(values.get(m, math.nan)) and values[m] >= values[move] - .10}
    return "zero", alternatives


def risks(worlds, keys):
    moves = {key: chess.Move.from_uci(key) for key in keys}
    total = 0.
    counts = dict.fromkeys(keys, 0.)
    for board, weight in worlds:
        total += weight
        for key, move in moves.items():
            counts[key] += weight * risk_bit(board, move)
    return {key: count / total for key, count in counts.items()} if total else {}


def carry(previous, previous_view, post_view, next_view, allowed, white):
    order = lambda fen: hashlib.sha256(("fogitos-hidden-reply-01:" + fen).encode()).digest()
    parents = sorted(set(previous["roots"]), key=order)[:8]
    move = chess.Move.from_uci(previous["move"])
    for fen in parents:
        board = FowBoard(fen)
        assert board.turn == white and observation(board, white) == previous_view and move in fow_moves(board)
        board.push(move)
        if exposed(board) or board.halfmove_clock >= 100 or observation(board, white) != post_view:
            continue
        replies = fow_moves(board)
        for reply in replies:
            board.push(reply)
            if (not exposed(board) and board.halfmove_clock < 100 and observation(board, white) == next_view
                    and set(fow_moves(board)) == allowed):
                yield board, 1 / (len(parents) * len(replies))
            board.pop()


def pick(risk, chosen, candidates):
    if not risk or risk[chosen] < .05:
        return chosen
    alternatives = [m for m in candidates if risk[chosen] - risk[m] >= .05]
    return min(alternatives, key=lambda m: (-candidates[m], m), default=chosen)


def predict_game(game):
    replay = read(ROOT / game["replay"])
    side = game["side"]
    white = side == "white"
    stream = Stream(side)
    rows = {row["ply"]: row for row in map(json.loads, (ROOT / game["telemetry"]).read_text().splitlines())}
    results = []
    frames = replay["frames"]
    for ply, frame in enumerate(frames[:-1]):
        feature = stream.observe(frame[side], frame["clocks"][int(not white)])
        if feature is None:
            continue
        row = rows[ply]
        chosen = row["move"]
        stream.record(chosen)
        if ply < 24:
            continue
        legal = feature["legal"]
        classification, alternatives = native_menu(row, legal)
        previous = rows[ply - 2]
        entry = dict(game=game["id"], family=game["connectedGroup"], ply=ply, guard=classification,
                     move=chosen, shadow=chosen, current=chosen)
        results.append(entry)
        if (not alternatives or not previous["roots"] or not row["roots"] or previous["source"] != "search"
                or previous["error"] is not None):
            continue
        moves = [chosen, *alternatives]
        allowed = {chess.Move.from_uci(m) for m in legal}
        start = time.perf_counter()
        past = risks(carry(previous, frames[ply-2][side], frames[ply-1][side], feature["view"], allowed, white), moves)
        elapsed = time.perf_counter() - start
        current = []
        for fen in row["roots"]:
            board = FowBoard(fen)
            assert board.turn == white and observation(board, white) == feature["view"] and set(fow_moves(board)) == allowed
            current.append((board, 1.))
        now = risks(current, moves)
        entry.update(eligible=True, supported=bool(past), seconds=elapsed, shadow=pick(past, chosen, alternatives),
                     current=pick(now, chosen, alternatives), currentRisk=now[chosen], priorRisk=past.get(chosen),
                     priorAlternativeRisk=past.get(pick(past, chosen, alternatives)))
    return results


def audit(games, out):
    decisions = read(out / "choices.json")
    indexed = defaultdict(dict)
    for decision in decisions:
        indexed[decision["game"]][decision["ply"]] = decision
    counts = Counter()
    fatal_types = Counter()
    examples = []
    exclusive_families = set()
    costs = []
    for g in games:
        b = FowBoard()
        frames = read(ROOT / g["replay"])["frames"]
        for ply, frame in enumerate(frames[:-1]):
            r = indexed[g["id"]].get(ply)
            if r is not None:
                chosen = r["move"]
                assert chosen == frames[ply+1]["move"] and observation(b, b.turn) == frame[g["side"]]
                actions = {m: chess.Move.from_uci(m) for m in (chosen, r["shadow"], r["current"])}
                assert set(actions.values()) <= set(fow_moves(b))
                labels = {m: risk_bit(b, move) for m, move in actions.items()}
                original = labels[chosen]
                if original:
                    fatal_types[r["guard"]] += 1
                if r.get("eligible"):
                    counts["eligible"] += 1
                    counts["supported"] += r["supported"]
                    costs.append(r["seconds"])
                for arm in ("shadow", "current"):
                    switch = r[arm] != chosen
                    counts[arm + "Switches"] += switch
                    counts[arm + "Saves"] += original > labels[r[arm]]
                    counts[arm + "NewlyFatal"] += original < labels[r[arm]]
                if original and labels[r["current"]] and not labels[r["shadow"]]:
                    counts["exclusiveSaves"] += 1
                    exclusive_families.add(r["family"])
                if original or r["shadow"] != chosen or r["current"] != chosen:
                    examples.append(dict(**r, actual=labels))
            b.push_uci(frames[ply+1]["move"])
    gate = (counts["exclusiveSaves"] >= 3 and len(exclusive_families) >= 2 and counts["shadowNewlyFatal"] == 0
            and counts["shadowSaves"] >= .1 * counts["shadowSwitches"])
    save(out / "adjudication.json", examples)
    return dict(games=len(games), families=len({g["connectedGroup"] for g in games}), decisions=len(decisions),
                counts=counts, fatalGuardStatus=fatal_types, exclusiveFamilies=sorted(exclusive_families),
                secondsMedian=statistics.median(costs), secondsP95=statistics.quantiles(costs, n=100)[94],
                gate=gate, choicesSha256=sha(out / "choices.json"), protocolSha256=sha(PLAN), sourceSha256=sha(Path(__file__)))


if __name__ == "__main__":
    with compute_slot("archived cross-turn support vs completed risks"):
        plan = read(PLAN)
        games = [g for g in read(ROOT / plan["inventory"]) if g["role"] == "development"]
        assert len(games) == 72
        dest = ROOT / plan["output"]
        dest.mkdir(exist_ok=False)
        choices = []
        for game in games:
            assert sha(ROOT / game["replay"]) == game["replaySha256"]
            assert sha(ROOT / game["telemetry"]) == game["telemetrySha256"]
            choices.extend(predict_game(game))
        save(dest / "choices.json", choices)
        summary = audit(games, dest)
        save(dest / "result.json", summary)
        print(json.dumps(summary))
