"""Actual-controller check of the first completed pass / next expansion boundary."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def run(package, case_path, mode):
    sys.path[:0] = [str(package), str(package/'correctness/native'),
        str(package/'correctness/source/src'), str(package/'runtime/site-packages'),
        str(package/'vendor/mit-starter'), str(ROOT)]
    import chess
    import fow_bounded as b
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit import policy
    configure(package/'runtime/stockfish', enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    case = json.loads(case_path.read_text())
    assert set(case) == {'observations','ownMoves','side','ply','clock','seed'}
    controller = policy.Controller(case['side']=='white', case['seed'], catastrophe_shortcircuit=True)
    assert Path(b.__file__).resolve() == package/'correctness/source/src/fow_bounded.py'
    enabled = mode in ('on', 'fault_on', 'timed')
    if mode not in ('original', 'fault_original'):
        assert b.ENABLE_PRE_EXPANSION_CHECKPOINT
        b.ENABLE_PRE_EXPANSION_CHECKPOINT = enabled
    if mode in ('original', 'off', 'on'):
        b.refinement_iterations = lambda _maximum: range(64)
        b.refinement_stop = lambda: False
    completed_passes = 0
    injected = 0
    if mode.startswith('fault_'):
        old_getattr = b.EqProxy.__getattr__
        def access(proxy, name):
            method = old_getattr(proxy, name)
            if name != 'equilibrium_pass_reach_weighted':
                return method
            def completed(*args, **kwargs):
                nonlocal completed_passes
                value = method(*args, **kwargs)
                completed_passes += 1
                return value
            return completed
        b.EqProxy.__getattr__ = access
        evaluator = controller.strategy._engine._stockfish
        original = evaluator.evaluate_children
        def stop_next_expansion(*args, **kwargs):
            nonlocal injected
            if completed_passes:
                injected += 1
                raise b.BudgetExpired('injected first post-pass expansion deadline')
            return original(*args, **kwargs)
        evaluator.evaluate_children = stop_next_expansion
    try:
        expiry = time.monotonic()+120
        for ply, view in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                controller.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            controller.accept([view])
            controller.enum.advance(expiry)
            assert controller.enum.native.finished(), ('private reconstruction deadline', ply)
        assert controller.history.ply == case['ply'] and controller.own is None
        legal = sorted(m.uci() for m in controller.history.legal_moves())
        move, row = controller.play([], 30. if mode == 'timed' else case['clock'],
                                    .5 if mode == 'timed' else 2.)
        assert move.uci() == row['move'] and move.uci() in legal
        assert row['decisionSeconds'] <= row['budgetSeconds']+.05
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        assert bool((row.get('preExpansionCheckpoint') or {}).get('enabled')) == enabled
        if mode == 'fault_original':
            assert completed_passes == injected == 1
            assert row['source'] == 'emergency' and row['iterations'] == 0
            assert row['error'] == 'injected first post-pass expansion deadline'
            assert row['anytimeSearch']['checkedMove'] is None
        else:
            assert row['source'] in ('search','search_checkpoint') and row['iterations'] > 0
            assert row['kingGuard']['completed'] and row['kingGuard']['output'] == row['move']
            assert row['anytimeSearch']['checkedMove'] == row['move']
            assert row['anytimeSearch']['checkedEndpoint'] == row['endpoint']
            assert row['anytimeSearch']['checkedDigest'] == row['digest']
            assert row['error'] is None
            if mode == 'fault_on':
                assert completed_passes == injected == 1
                assert row['iterations'] == 1 and row['searchInterrupted']
        return dict(passed=True, mode=mode, case=str(case_path.relative_to(ROOT)),
            legal=legal, completedPasses=completed_passes, injectedExpansions=injected, turn=row)
    finally:
        controller.close()


if __name__ == '__main__':
    package, case, mode, output = sys.argv[1:]
    result = run(Path(package).resolve(), Path(case).resolve(), mode)
    with Path(output).open('x') as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
