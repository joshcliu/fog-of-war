"""Isolated authentic private-history probe of the frozen candidate package."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def run(package, case_path, mode, increment):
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
    c = policy.Controller(case['side']=='white', case['seed'], catastrophe_shortcircuit=True)
    assert Path(b.__file__).resolve() == package/'correctness/source/src/fow_bounded.py'
    c.strategy._i_sample_size = 128
    native = mode not in ('parent', 'off')
    if mode != 'parent':
        assert b.ENABLE_NATIVE_POLICY_COMMIT
        b.ENABLE_NATIVE_POLICY_COMMIT = native
    if mode in ('parent','off','on'):
        # Fixed work is only for source parity; actual games retain the deadline.
        b.refinement_iterations = lambda _maximum: range(64)
        b.refinement_stop = lambda: False
    if native:
        def forbidden(*args, **kwargs):
            raise AssertionError('native policy entered an optional material override')
        c.strategy._engine._commit_material_check = forbidden
        c.strategy._engine._catastrophe_prune = forbidden
    if mode == 'expansion':
        evaluator = c.strategy._engine._stockfish
        original = evaluator.evaluate_children
        def cancelled(*args, **kwargs):
            if getattr(b.CURRENT, 'fully_checked_decision', None):
                raise b.BudgetExpired('injected later expansion cancellation')
            return original(*args, **kwargs)
        evaluator.evaluate_children = cancelled
    elif mode == 'hard':
        original = b.prime_complete_decision
        def prime(solution):
            original(solution)
            if getattr(b.CURRENT, 'fully_checked_decision', None):
                b.CURRENT.deadline = b.CURRENT.search_deadline = time.monotonic()-1
        b.prime_complete_decision = prime
    elif mode == 'late_commit':
        original = b.commit_stage
        def commit(name, move):
            kept = getattr(b.CURRENT, 'fully_checked_decision', None)
            if kept and not getattr(b.CURRENT, 'priming_decision', False):
                move = next(m for m in b.CURRENT.legal_moves if m != kept['move'])
                b.CURRENT.deadline = b.CURRENT.search_deadline = time.monotonic()-1
            return original(name, move)
        b.commit_stage = commit
    snapshots = []
    old_exit = b.Turn.__exit__
    def exit_turn(turn, *args):
        kept = getattr(turn, 'fully_checked_decision', None)
        snapshots.append(dict(move=kept['move'].uci() if kept else None,
            iterations=kept['iterations'] if kept else 0, kind=kept.get('kind') if kept else None,
            retained=getattr(turn,'used_checked_checkpoint',False),
            endpoint=kept['endpoint'] if kept else None, digest=kept['digest'] if kept else None))
        return old_exit(turn, *args)
    b.Turn.__exit__ = exit_turn
    try:
        expiry = time.monotonic()+120
        for ply, view in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                c.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            c.accept([view])
            c.enum.advance(expiry)
            assert c.enum.native.finished(), ('private reconstruction deadline', ply)
        assert c.history.ply == case['ply'] and c.own is None
        legal = sorted(m.uci() for m in c.history.legal_moves())
        move, row = c.play([], case['clock'], increment)
        assert move.uci() == row['move'] and move.uci() in legal
        assert row['source'] in ('search','search_checkpoint') and row['iterations'] > 0
        assert row['kingGuard']['completed'] and row['kingGuard']['output'] == row['move']
        assert row['decisionSeconds'] <= row['budgetSeconds']+.05
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        kept = snapshots[-1]
        assert kept['move'] == row['move'] and kept['endpoint'] == row['endpoint']
        assert kept['digest'] == row['digest']
        if native:
            assert row['nativePolicyCommit']['enabled'] and kept['kind'] == 'king_checked_policy'
            assert row['guards'] == []
        if mode == 'expansion':
            assert row['searchInterrupted'] and row['error'] is None
        elif mode in ('hard','late_commit'):
            assert row['source'] == 'search_checkpoint' and kept['retained']
            assert row['error'] == 'whole-turn commit deadline' and row['commits'][-1][1] == row['move']
        else:
            assert row['error'] is None
        return dict(passed=True, mode=mode, case=str(case_path.relative_to(ROOT)),
                    legal=legal, turn=row, saved=kept)
    finally:
        c.close()


if __name__ == '__main__':
    package, case, mode, increment, dest = sys.argv[1:]
    result = run(Path(package).resolve(), Path(case).resolve(), mode, float(increment))
    with Path(dest).open('x') as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
