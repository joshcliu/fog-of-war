"""Closed artifact audit and independently written Python-referee oracle.

Does not load the rollout implementation, learned models or Linux libraries.
It checks the frozen diagnostic; it neither generates new cases nor retests
strength. Its separate output preserves the original experiment verbatim.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import candidates
from benchmarks.compute_slot import compute_slot


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def oracle(case):
    """Whole-board rules are internal; scoring uses only the mover's view."""
    root_side = case['side'] == 'white'
    leaves = 0
    def policy(board, previous, last):
        view = observation(board, board.turn)
        rights = board.clean_castling_rights() & (chess.BB_RANK_1 if board.turn else chess.BB_RANK_8)
        legal = candidates(view, board.turn, rights, previous)[1]
        assert {m.uci() for m in legal} == {m.uci() for m in fow_moves(board)}
        material = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 100, '-': 0, '?': 0}
        scores = {}
        for move in legal:
            action = move.uci()
            score = 10 * material[view[move.to_square].lower()] + material.get(action[4:], 0)
            if last and action[:4] == last[2:4] + last[:2]:
                score -= .1
            scores[action] = score
        ranked = sorted(scores, key=lambda a: (-scores[a], a))[:2]
        return [(ranked[0], 1.)] if len(ranked) == 1 else [(ranked[0], .75), (ranked[1], .25)]

    def step(board, history, last_moves, action, remaining):
        before = (observation(board, False), observation(board, True))
        old_turn = board.turn
        move = chess.Move.from_uci(action)
        assert move in fow_moves(board)
        child = board.copy(stack=False)
        child.push(move)
        counts = history.copy()
        counts[position_key(child)] += 1
        last = list(last_moves)
        last[int(old_turn)] = action
        return visit(child, counts, before, tuple(last), remaining)

    def visit(board, counts, previous, last, remaining):
        nonlocal leaves
        terminal = outcome(board, counts)
        if terminal or remaining == 0:
            leaves += 1
            value = (1. if terminal[0] == '1-0' else -1. if terminal[0] == '0-1' else 0.) if terminal else 0.
            return value if root_side else -value
        return math.fsum(probability * step(board, counts, last, action, remaining - 1)
                         for action, probability in policy(board, previous[int(board.turn)], last[int(board.turn)]))

    values = {a: 0. for a in case['actions']}
    contexts = set()
    for fen, weight in zip(case['fens'], case['weights']):
        board = FowBoard(fen)
        assert board.turn == root_side
        view = observation(board, root_side)
        contexts.add(view)
        assert view == case['private']['view']
        counts = Counter({position_key(board): 1})
        assert outcome(board, counts) is None
        for action in case['actions']:
            values[action] += weight * step(board, counts, (None, None), action, case['horizon'] - 1)
    assert len(contexts) == 1
    return values, leaves


def audit(plan_path):
    plan = read(plan_path)
    folder = ROOT / plan['output']
    frozen = {p: digest(ROOT / p) for p in plan['hashes']}
    assert frozen == plan['hashes'] == read(folder / 'inputs-before.json') == read(folder / 'inputs-after.json')
    assert digest(ROOT / 'dist/fogitos-selected-2026-11-13.zip') == plan['releaseSha256']
    assert read(folder / 'terminal.json')['completed']
    assert not (folder / 'failure.json').exists()
    contracts = read(folder / 'contracts.json')
    assert contracts['passed'] and contracts['interruptedEqualsUninterrupted']
    assert contracts['pawnCaptureVisibilityRegression'] and contracts['hiddenFieldsRejected']
    rows = read(folder / 'results.json')
    assert len(rows) == len(plan['jobs']) == 24
    assert Counter(row['side'] for row in rows) == {'white': 12, 'black': 12}
    total_leaves = 0
    all_runs = {b: [] for b in (32, 128, 512)}
    examples = []
    for row, job in zip(rows, plan['jobs']):
        case_folder = ROOT / job['output']
        case = read(case_folder / 'case.json')
        saved = read(case_folder / 'oracle.json')
        assert row == read(case_folder / 'summary.json')
        assert case['id'] == row['id'] == f"case-{job['index']:02d}"
        assert case['seed'] == job['caseSeed'] and len(set(case['fens'])) == 8
        assert sorted(round(w * 36) for w in case['weights']) == list(range(1, 9))
        values, leaves = oracle(case)
        total_leaves += leaves
        assert all(abs(values[a] - saved[key][a]) < 1e-12 for a in values
                   for key in ('private', 'independentReference'))
        nonflat = max(values.values()) - min(values.values()) >= .1
        difference = max(abs(values[a] - saved['clairvoyantControl'][a]) for a in values)
        assert nonflat == row['nonflat'] and abs(difference - row['clairvoyantDifference']) < 1e-12
        assert len(row['runs']) == 9
        for seed in job['sampleSeeds']:
            rng, counts = random.Random(seed), [0] * 8
            for number in range(1, 513):
                point = rng.random()
                cumulative = 0.
                for i, weight in enumerate(case['weights']):
                    cumulative += weight
                    if point < cumulative:
                        counts[i] += 1
                        break
                for _ in range(case['horizon']):
                    rng.random()
                if number not in all_runs:
                    continue
                run = next(r for r in row['runs'] if r['seed'] == seed and r['budget'] == number)
                sample = run['snapshot']
                assert sample['rounds'] == number and sample['worldCounts'] == counts and not sample['pending']
                estimated = {a: sample['sums'][i] / number for i, a in enumerate(case['actions'])}
                assert estimated == sample['values']
                assert sample['chosen'] == max(case['actions'], key=lambda a: estimated[a])
                assert all(abs(s) <= q <= number for s, q in zip(sample['sums'], sample['squareSums']))
                squared = statistics.mean((estimated[a] - values[a])**2 for a in values)
                regret = max(values.values()) - values[sample['chosen']]
                assert abs(squared - run['squaredError']) < 1e-12 and abs(regret - run['exactRegret']) < 1e-12
                assert run['seconds'] > 0 and run['chunkSeconds'] > 0
                all_runs[number].append(run)
        if difference > .05:
            examples.append(dict(case=case['id'], private=values, clairvoyant=saved['clairvoyantControl']))
    metrics = {}
    for budget, runs in all_runs.items():
        assert len(runs) == 72
        metrics[str(budget)] = dict(rmse=math.sqrt(statistics.mean(r['squaredError'] for r in runs)),
            meanExactRegret=statistics.mean(r['exactRegret'] for r in runs),
            worstExactRegret=max(r['exactRegret'] for r in runs),
            p95Seconds=sorted(r['seconds'] for r in runs)[math.ceil(.95 * len(runs)) - 1],
            samples=len(runs), totalTransitions=sum(r['snapshot']['steps'] for r in runs))
    gate = read(folder / 'gate.json')
    assert metrics == gate['metrics']
    checks = [sum(r['nonflat'] for r in rows) >= 8,
              any(r['clairvoyantDifference'] > .01 for r in rows),
              metrics['512']['rmse'] <= .08,
              metrics['512']['rmse'] <= .8 * metrics['32']['rmse'],
              metrics['512']['meanExactRegret'] <= .04,
              metrics['512']['worstExactRegret'] <= .25,
              metrics['128']['p95Seconds'] <= 1., metrics['512']['p95Seconds'] <= 4.]
    assert list(gate['checks'].values()) == checks and gate['diagnosticGate'] == all(checks)
    artifacts = {str(p.relative_to(ROOT)): digest(p) for p in sorted(folder.rglob('*')) if p.is_file()}
    return dict(passed=True, diagnosticGate=all(checks), sourcePins=len(frozen),
        cases=len(rows), sampleCheckpoints=sum(map(len, all_runs.values())),
        independentlyEnumeratedLeaves=total_leaves, metrics=metrics, examples=examples,
        artifactHashes=artifacts, sourceHashes=frozen, protocolSha256=digest(plan_path),
        reviewerSha256=digest(Path(__file__)), playingGames=0, strengthQualified=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    try:
        with (ROOT / 'results/.source-slot.lock').open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with compute_slot('closed-private-rollout-review'):
                result = audit(args.plan)
        result.update(seconds=time.monotonic() - started, finishedAt=datetime.now(timezone.utc).isoformat())
        (args.output / 'review.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps({k: v for k, v in result.items() if k not in ('artifactHashes', 'sourceHashes', 'examples')}, indent=2))
    except BaseException:
        (args.output / 'failure.txt').write_text(traceback.format_exc())
        raise


if __name__ == '__main__':
    main()
