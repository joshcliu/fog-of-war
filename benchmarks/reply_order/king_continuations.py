"""Check short contingent king defenses on private, sampled Fogitos positions."""
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot

PLAN = ROOT / "benchmarks/plans/local-private-king-continuations-2026-11-14.json"


def royal_win(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def inspect_world(board, first):
    """A single board contributes constraints on our next decision, one per opponent reply."""
    side = board.turn
    assert not royal_win(board) and first in board.generate_pseudo_legal_moves()
    board.push(first)
    immediate = royal_win(board)
    groups = {}
    branches = 0
    local_failure = False
    if not immediate:
        before_reply = observation(board, side)
        for reply in fow_moves(board):
            board.push(reply)
            branches += 1
            if not royal_win(board):
                options = fow_moves(board)
                safe = set()
                for action in options:
                    board.push(action)
                    if not royal_win(board):
                        safe.add(action.uci())
                    board.pop()
                key = (before_reply, observation(board, side), tuple(sorted(move.uci() for move in options)))
                groups[key] = groups.get(key, safe) & safe
                local_failure |= not safe
            board.pop()
    board.pop()
    return immediate, local_failure, groups, branches


def evaluate(worlds):
    groups = {}
    appearances = Counter()
    for _, _, constraints, _ in worlds:
        for key, safe in constraints.items():
            groups[key] = groups.get(key, safe) & safe
            appearances[key] += 1
    immediate = sum(row[0] for row in worlds)
    oracle = not immediate and not any(row[1] for row in worlds)
    conflicts = sum(not options for options in groups.values())
    return dict(immediateLossWorlds=immediate, oracle=oracle, private=not immediate and not conflicts,
                unresolvedGroups=conflicts, sharedGroups=sum(n > 1 for n in appearances.values()),
                branches=sum(row[3] for row in worlds))


def safer(pair):
    original, alternative = pair
    return (original["immediateLossWorlds"] == alternative["immediateLossWorlds"] == 0
            and not original["private"] and alternative["private"])


def options(row):
    guard = row.get("kingGuard") or {}
    if row["source"] != "search" or not guard.get("completed"):
        return None, "no completed search and independent guard"
    chosen = row["move"]
    scores, risks = guard["values"], guard["counts"]
    if chosen not in scores or chosen not in risks or risks[chosen][0] <= 0:
        return None, "chosen move lacks guard or value"
    n, lost = risks[chosen]
    alternatives = [move for move, value in scores.items()
                    if move != chosen and value >= scores[chosen] - 0.2 and move in risks
                    and risks[move][0] == n and risks[move][1] <= lost]
    if not alternatives:
        return None, "no similarly valued alternate with equal or lower immediate risk"
    return [chosen, min(alternatives, key=lambda move: (-scores[move], move))], None


def run():
    plan = read(PLAN)
    panel = read(ROOT / plan["panel"])
    evidence = []
    for case in panel["cases"]:
        replay_path = ROOT / case["path"]
        trace_path = replay_path.with_name("candidate.jsonl")
        assert sha(replay_path) == case["sha256"]
        with trace_path.open() as stream:
            row, = [row for row in map(json.loads, stream) if row["ply"] == case["ply"]]
        detail = dict(id=case["id"], ply=case["ply"], traceHash=sha(trace_path))
        evidence.append(detail)
        moves, reason = options(row)
        if reason:
            detail["excluded"] = reason
            continue
        distinct = {}
        for fen in sorted(row["roots"]):
            board = FowBoard(fen)
            distinct.setdefault(position_key(board), fen)
        if len(distinct) < 8:
            detail["excluded"] = "fewer than eight distinct sampled positions"
            continue
        fens = sorted(distinct.values(), key=lambda fen: hashlib.sha256((case["id"] + fen).encode()).digest())[:16]
        boards = [FowBoard(fen) for fen in fens]
        private = observation(boards[0], boards[0].turn)
        assert all(observation(board, board.turn) == private for board in boards)
        columns = [[inspect_world(board, chess.Move.from_uci(move)) for board in boards] for move in moves]
        discovery = [evaluate(col[::2]) for col in columns]
        validation = [evaluate(col[1::2]) for col in columns]
        pooled = [evaluate(col) for col in columns]
        proposed = safer(discovery)
        detail.update(moves=moves, roots=fens, discovery=discovery, validation=validation,
                      pooled=pooled, proposed=proposed)
        if proposed:
            game = read(replay_path)
            actual = FowBoard()
            for frame in game["frames"][1:case["ply"] + 1]:
                actual.push_uci(frame["move"])
            assert observation(actual, actual.turn) == private
            detail["refereeWorld"] = [evaluate([inspect_world(actual, chess.Move.from_uci(move))]) for move in moves]
    eligible = [r for r in evidence if "pooled" in r]
    proposals = [r for r in eligible if r["proposed"]]
    agreements = sum(safer(r["validation"]) and safer(r["pooled"]) for r in proposals)
    # Count every reversal, including moves that immediately expose our king.
    def reversal(pair):
        return pair[0]["private"] and not pair[1]["private"]
    reversals = sum(reversal(r["validation"]) or reversal(r["refereeWorld"]) for r in proposals)
    summary = dict(parents=len(evidence), eligible=len(eligible), proposed=len(proposals),
                   confirmedOnValidationAndPooled=agreements, reversals=reversals,
                   eligibleRoyalBranches=sum(v["branches"] for r in eligible for v in r["pooled"]),
                   oraclePrivateDifferences=sum(v["oracle"] != v["private"] for r in eligible for v in r["pooled"]),
                   exclusions=dict(Counter(r["excluded"] for r in evidence if "excluded" in r)),
                   qualified=len(proposals) >= 3 and agreements >= 2 and reversals == 0)
    return dict(plan=sha(PLAN), panel=sha(ROOT / plan["panel"]), source=sha(Path(__file__)),
                summary=summary, evidence=evidence)


if __name__ == "__main__":
    with compute_slot("private contingent king defense audit"):
        started = time.monotonic()
        result = run()
        result["seconds"] = time.monotonic() - started
        save(ROOT / read(PLAN)["output"], result)
        print(json.dumps(result["summary"]))
