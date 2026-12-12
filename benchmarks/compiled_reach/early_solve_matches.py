"""Matched games of the prequalified eight-then-128-root search package."""
import argparse
from collections import Counter
from math import isfinite
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
if __name__ == '__main__':
    os.environ.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')

from benchmarks.compiled_reach import memory_matches
from benchmarks.compiled_reach.early_solve import ARCHIVE
from benchmarks.compiled_reach.fast_material_matches import activation as parent_activation
from benchmarks.compiled_reach.memory_game_audit import audit as parent_audit
from benchmarks.compiled_reach.native_policy_matches import summarize
from benchmarks.live_belief import matches, study as live
from benchmarks.submission_composition.study import read, sha, unpack

verify_parent = live.verify_retained
memory_activation = memory_matches.activation
EARLY_KIND = 'early_king_checked_policy'
SOFT_DEADLINES = {'whole-turn commit deadline', 'whole-turn search deadline',
                  'Stockfish turn deadline; stop requested', 'Stockfish drain deferred to next turn'}


def check_early(row):
    info = row['earlySolve']
    if info['attempted']:
        assert info['roots'] == 8 < info['wideRoots'] <= min(128, row['currentWorlds'])
        assert 0 <= info['allowance'] <= .180001 and isfinite(info['seconds']) and info['seconds'] >= 0
    if info['ready']:
        assert info['attempted'] and info['passes'] == 1
        assert info['endpoint'] == row['ply'] == row['endpoint'] and info['digest'] == row['digest']
    checked = row['anytimeSearch']
    assert (checked['checkedKind'] == EARLY_KIND) == info['used']
    if info['used']:
        assert info['ready'] and checked['usedCheckedCheckpoint'] and row['source'] == 'search_checkpoint'
        assert row['iterations'] == checked['checkedIterations'] == info['passes']
        assert len(set(row['roots'])) == len(row['roots']) == info['roots']
        guard = row['kingGuard']
        assert guard['completed'] and 0 < guard['worlds'] <= min(1000, row['currentWorlds'])
        assert row['move'] == guard['output'] == info['move'] == checked['checkedMove']
        support, exposed = guard['counts'][row['move']]
        assert 0 <= exposed <= support <= guard['worlds'] and support > 0
        assert guard['endpoint'] == checked['checkedEndpoint'] == row['endpoint']
        assert guard['digest'] == checked['checkedDigest'] == row['digest']
        assert row['commits'][-1] == ['fully_checked_checkpoint', row['move']]


def verify_retained(row, frame):
    if (row.get('earlySolve') or {}).get('used'):
        check_early(row)
        assert row['error'] in SOFT_DEADLINES, row['error']
        verify_parent(dict(row, error='whole-turn commit deadline'), frame)
    else:
        verify_parent(row, frame)


def audit(replay, groups, game, specs, clock):
    normalized = []
    for rows in groups:
        group = []
        for row in rows:
            if 'earlySolve' in row:
                check_early(row)
                if row['earlySolve']['used']:
                    # The legacy auditor recognizes only the wide solver's checkpoint name.
                    row = dict(row, anytimeSearch=dict(row['anytimeSearch'], checkedKind='king_checked_policy'))
            group.append(row)
        normalized.append(group)
    return parent_audit(replay, normalized, game, specs, clock)


def activation(rows, arm):
    assert rows
    if arm != 'memory':
        assert all('earlySolve' not in row for row in rows)
        return parent_activation(rows, 'release' if arm == 'release' else 'memory')
    counts = Counter()
    for row in rows:
        check_early(row)
        info = row['earlySolve']
        counts.update(earlyAttempts=int(info['attempted']), earlyReady=int(info['ready']), earlyUsed=int(info['used']))
        if not info['used']:
            counts.update(parent_activation([row], 'memory'))
            continue
        # The published small tree and the unfinished wide initializer have different root counts.
        counts.update(memory_activation([row], 'memory'))
        boot = row['boundedBootstrap']
        assert row['fastMaterial'] and boot['enabled'] and boot['remainingFraction'] == .5
        assert row['bootstrapBlueprint']['enabled'] and row['bootstrapBlueprint']['cancelled'] in (0, 1)
        assert 0 <= boot['material'] <= boot['roots'] <= info['wideRoots'] and boot['cancelled'] in (0, 1)
        for key in ('material', 'evaluated', 'cancelled'):
            counts['bootstrap' + key] += boot[key]
    return dict(counts)


def build(plan, out):
    qual = read(ROOT / plan['qualification'])
    independent = read(ROOT / plan['independentReview'])
    archive = ROOT / plan['candidateArchive']
    assert qual['qualified'] and all(qual['gates'].values()) and independent['passed']
    assert sha(archive) == qual['package']['sha256'] == independent['package']['sha256']
    unpack(archive, out / 'memory/package', sha(archive))
    shutil.copyfile(archive, out / ARCHIVE)
    return dict(archive=sha(archive))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--game', type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.game is None:
        matches.run(plan, args.plan.resolve(), 'memory', ARCHIVE, build, summarize)
    else:
        with patch.object(memory_matches, 'activation', activation), patch.object(memory_matches, 'audit', audit), \
                patch.object(live, 'verify_retained', verify_retained):
            memory_matches.game(plan, args.game)
