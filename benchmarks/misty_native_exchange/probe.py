"""Preregistered, diagnostic-only exact exchange port. Never starts a bot/game."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.probe import RecordedPool
from benchmarks.misty_native_exchange.binding import Exchange


def read(path):
    return json.loads(Path(path).read_text())


def setup(plan, out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'], enabled=True)
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.cfr import gt_cfr
    from fow_chess.engine_profile import PROFILES
    PROFILES['v1.6'].apply_process_flags()
    build = read(out/'build.json')
    assert sha(out/build['library']) == build['librarySha256']
    return runtime, engine_v2, gt_cfr, Exchange(out/build['library'], runtime)


def build(plan, out):
    assert sys.platform == 'darwin', 'This initial protocol is Mac only'
    source = ROOT/'benchmarks/misty_native_exchange/exchange.cpp'
    library = out/'exchange.dylib'
    command = ['c++', '-O3', '-std=c++17', '-Wall', '-Wextra', '-Werror',
               '-dynamiclib', str(source), '-o', str(library)]
    version = subprocess.run(['c++', '--version'], check=True, capture_output=True, text=True).stdout
    subprocess.run(command, check=True, timeout=plan['buildSeconds'])
    return dict(passed=True, command=command, compiler=version, sourceSha256=sha(source),
                library=library.name, librarySha256=sha(library))


def private_cases(plan):
    data = read(ROOT/plan['inputs'])
    assert data['refereeTruthIncluded'] is False
    assert len(data['cases']) == 18
    from referee import FowBoard, observation
    for case in data['cases']:
        for fen in case['roots']:
            board = FowBoard(fen)
            assert board.turn == (case['side'] == 'white')
            assert observation(board, board.turn) == case['observation']
    return data['cases']


def contracts(plan, out):
    import chess
    runtime, engine_v2, gt_cfr, native = setup(plan, out)
    parent = gt_cfr._max_opponent_material_gain
    cases = private_cases(plan)
    count = 0
    rows = []

    def compare(board, label):
        nonlocal count
        before = board.fen(en_passant='fen')
        for side in (False, True):
            for threshold in (0, 100, 300, 330, 500, 900, 20000):
                expected = parent(board, side, threshold)
                actual = native(board, side, threshold)
                assert actual == expected, (label, before, side, threshold, expected, actual)
                assert before == board.fen(en_passant='fen')
                count += 1

    for fixture in plan['fixtures']:
        b = chess.Board(fixture['fen'])
        for mirror in (False, True):
            board = b.mirror() if mirror else b
            compare(board, fixture['id']+str(mirror))
        rows.append(dict(id=fixture['id'], passed=True))
    rng = random.Random(plan['seed'])
    board = chess.Board()
    for index in range(plan['syntheticPositions']):
        moves = list(board.legal_moves)
        if not moves or index % 80 == 0:
            board = chess.Board()
            moves = list(board.legal_moves)
        board.push(rng.choice(moves))
        compare(board, 'synthetic-'+str(index))
    # Every recorded root and every pseudo-legal next move, without outcome
    # selection. These are private-root function tests, not counterfactual games.
    private_positions = 0
    for case in cases:
        for fen in dict.fromkeys(case['roots']):
            root = chess.Board(fen)
            compare(root, case['id']+':root')
            private_positions += 1
            for move in root.generate_pseudo_legal_moves():
                after = root.copy(stack=False)
                after.push(move)
                compare(after, case['id']+':'+move.uci())
                private_positions += 1
    # The native error contract must fail closed and cannot publish a partial score.
    bits = (ctypes.c_uint64 * 8)()
    assert native.function(bits, 0, 1, 300., 0.) == -2
    assert native.function(bits, 0, 1, float('nan'), .01) == -1
    assert native.function(bits, 2, 1, 300., .01) == -1
    bits[0] = bits[1] = bits[2] = 1
    assert native.function(bits, 0, 1, 300., .01) == -1
    bits[1] = 0
    bits[3] = 1
    assert native.function(bits, 0, 1, 300., .01) == -1
    bits[3] = bits[2] = 0
    assert native.function(bits, 0, 1, 300., .01) == -1
    before_calls = native.calls
    with runtime.Turn(time.monotonic()-1, time.monotonic()-1, 0, 'expired') as turn:
        turn.guard_active = True
        try:
            native(chess.Board(), True, 300)
        except runtime.BudgetExpired:
            pass
        else:
            raise AssertionError('Expired input entered native calculation')
    assert native.calls == before_calls
    assert gt_cfr._max_opponent_material_gain is parent and runtime.CURRENT is None
    return dict(passed=True, scalarComparisons=count, privatePositions=private_positions,
                syntheticPositions=plan['syntheticPositions'], fixtures=rows,
                invalidInputChecks=6, expiredBeforeEntry=True, sourceUnmodified=True,
                strengthEvidence=False)


def compare_guards(plan, out):
    import chess
    runtime, engine_v2, gt_cfr, native = setup(plan, out)
    assert read(out/'contracts.json')['passed']
    parent = gt_cfr._max_opponent_material_gain
    cases = private_cases(plan)
    full = []; timed = []; cancellation = []

    def invoke(case, enabled, seconds=None, interrupt=None):
        pool = RecordedPool(case['roots'])
        engine = SimpleNamespace(enumerator=pool, perspective=case['side']=='white',
            rng=random.Random(plan['seed']), _hv_prune_adaptive=None, _hv_prune_tau=None,
            _hv_prune_pref=None, _hv_prune_pmax=None, _hv_prune_king_floor=None)
        initial_rng = engine.rng.getstate()
        move = chess.Move.from_uci(case['move'])
        values = {chess.Move.from_uci(m):v for m,v in case['values'].items()}
        checks = 0; calls = 0
        original_check = runtime.guard_check

        def check():
            nonlocal checks
            checks += 1
            if interrupt is not None and checks >= interrupt:
                engine.rng.random()
                raise runtime.BudgetExpired('injected atomic cancellation')
            original_check()

        def evaluate(*args):
            nonlocal calls
            calls += 1
            return (native if enabled else parent)(*args)

        start = time.monotonic()
        end = float('inf') if seconds is None else start+seconds+.01
        with patch.object(gt_cfr, '_max_opponent_material_gain', evaluate), \
             patch.object(runtime, 'guard_check', check), \
             runtime.Turn(end, end, 0, 'private-native-guard', phase='commit') as turn:
            first = engine_v2.EngineV2._commit_material_check(engine, move, values)
            last = engine_v2.EngineV2._catastrophe_prune(engine, first, values,
                float(os.environ.get('FOW_HV_PRUNE_FRAC', '0')), {move:1.})
        elapsed = time.monotonic()-start
        assert gt_cfr._max_opponent_material_gain is parent and runtime.CURRENT is None
        assert last.uci() in case['legal'] and len(turn.guards) == 2
        assert engine.rng.getstate() == initial_rng
        for guard in turn.guards:
            if not guard['completed']:
                assert guard['input'] == guard['output']
        if seconds is not None:
            assert elapsed <= seconds+plan['maximumDeadlineOvershootSeconds']
        assert elapsed <= plan['maximumCallSeconds']
        return dict(move=last.uci(), stages=[(g['input'],g['output']) for g in turn.guards],
            stageCompleted=[g['completed'] for g in turn.guards],
            completed=all(g['completed'] for g in turn.guards), seconds=elapsed,
            evaluations=calls, samples=pool.samples, rng=repr(engine.rng.getstate()))

    for case in cases:
        trials = [(arm, invoke(case, arm)) for arm in (False,True,True,False)]
        assert all(r['completed'] for _,r in trials)
        for field in ('move', 'stages', 'samples', 'rng', 'evaluations'):
            assert all(r[field] == trials[0][1][field] for _,r in trials), (case['id'],field)
        full.append(dict(id=case['id'], roots=len(case['roots']), move=trials[0][1]['move'],
            baselineSeconds=statistics.median(r['seconds'] for a,r in trials if not a),
            nativeSeconds=statistics.median(r['seconds'] for a,r in trials if a),
            evaluations=trials[0][1]['evaluations'], exactCompletedParity=True))
        save(out/'full.json', full)
        for seconds in plan['deadlinesSeconds']:
            for order, arms in enumerate(((False,True), (True,False))):
                pair = {('native' if arm else 'baseline'):invoke(case,arm,seconds) for arm in arms}
                # A time-bound cancellation may publish a different stage. Only
                # both-completed comparisons must have identical final results.
                if all(r['completed'] for r in pair.values()):
                    assert pair['native']['move'] == pair['baseline']['move']
                timed.append(dict(id=case['id'], seconds=seconds, order=order,
                    baselineComplete=pair['baseline']['completed'],
                    nativeComplete=pair['native']['completed'],
                    baselineMove=pair['baseline']['move'], nativeMove=pair['native']['move']))
                save(out/'deadlines.json', timed)
    for case in cases[:2]:
        for at in (1,2,5,25):
            for arm in (False,True):
                result = invoke(case, arm, interrupt=at)
                assert not result['completed']
                cancellation.append(dict(id=case['id'], native=arm, at=at, passed=True))
    save(out/'cancellations.json', cancellation)
    ratio = sum(r['nativeSeconds'] for r in full)/sum(r['baselineSeconds'] for r in full)
    rescued = sum(not r['baselineComplete'] and r['nativeComplete'] for r in timed)
    reverse = sum(r['baselineComplete'] and not r['nativeComplete'] for r in timed)
    return dict(passed=ratio <= plan['gates']['elapsedRatioAtMost'] and
                rescued-reverse >= plan['gates']['netExtraCompletionsAtLeast'],
        integrityPassed=True, cases=len(cases), exactCompletedParity=True,
        elapsedRatio=ratio, extraCompletions=rescued, fewerCompletions=reverse,
        deadlinePairs=len(timed), cancellationChecks=len(cancellation),
        librarySha256=read(out/'build.json')['librarySha256'],
        strengthEvidence=False, newGames=0, automaticGameLaunch=False,
        limitations=plan['limitations'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('build','contracts','compare'))
    args = parser.parse_args(); plan = read(args.plan); out = ROOT/plan['output']
    if args.stage:
        fn = {'build':build, 'contracts':contracts, 'compare':compare_guards}[args.stage]
        result = fn(plan, out)
        save(out/({'build':'build.json','contracts':'contracts.json','compare':'gate.json'}[args.stage]), result)
        return
    with locked_job(args.plan) as job:
        for stage in ('build','contracts','compare'):
            job.run(stage, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                    '--stage', stage], plan['processSeconds'])
        job.record(mechanismGatePassed=read(out/'gate.json')['passed'])


if __name__ == '__main__':
    main()
