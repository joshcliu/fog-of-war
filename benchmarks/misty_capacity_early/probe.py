"""Fresh-seed scheduling factorial on saved, explicitly re-rooted private inputs."""
import argparse
import json
import math
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import save, sha


def structural():
    from benchmarks.misty_capacity_early import adapter
    from benchmarks.misty_deep_refinement.adapter import REQUIRED
    class Delegated(Exception):
        pass
    calls = []
    def execute(path, argv):
        calls.append((path, argv))
        raise Delegated
    args = [*REQUIRED, '--seed', '2030001']
    with patch.object(sys, 'argv', [adapter.__file__, *args]), patch.object(adapter.os, 'execv', execute):
        try:
            adapter.main()
        except Delegated:
            pass
        else:
            raise AssertionError('Default-off did not delegate')
    assert calls == [(sys.executable, [sys.executable, str(ROOT/'benchmarks/misty_tree_capacity/adapter.py'), *args])]
    with patch.object(sys, 'argv', [adapter.__file__, '--early-king-guard', '--large-tree', *args]):
        try:
            adapter.main()
        except ValueError as exc:
            assert str(exc) == 'Missing isolated source overlay'
        else:
            raise AssertionError('Missing source accepted')
    return dict(passed=True, defaultOffDelegates=True, requiresOverlay=True)


def decision(plan, case, arm, out):
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    large, early = arm in ('large', 'both'), arm in ('early', 'both')
    if large:
        from benchmarks.misty_tree_capacity.configuration import configure
        configure(manifest['stockfish'], ROOT/plan['overlay'], deep=True, large=True)
    else:
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'], enabled=True)
    import chess
    import fow_bounded as runtime
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_early_guard.controller import Controller
    from benchmarks.misty_early_guard.runtime import canonical_values
    from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator
    from benchmarks.misty_hidden_captor.integration import portable_read
    feature = ROOT/case['feature']
    inputs = json.loads(feature.read_text())
    side = inputs['color'] == 'white'
    controller = Controller(side, case['seed'], early_king_guard=early)
    engine = controller.strategy._engine
    original_prepare = runtime.prepare_king_guard
    try:
        for ply, text in enumerate(inputs['observations']):
            if str(ply-1) in inputs['ownMoves']:
                controller.own = chess.Move.from_uci(inputs['ownMoves'][str(ply-1)])
            controller.accept([text])
        assert len(controller.enum.events) == inputs['ply']
        assert controller.enum.digest == inputs['originSnapshot']['digest']
        legal = sorted(m.uci() for m in controller.history.legal_moves())
        for fen in inputs['roots']:
            board = FowBoard(fen)
            assert board.turn == side and observation(board, side) == controller.history.current
            assert sorted(m.uci() for m in fow_moves(board)) == legal
        controller.enum = IdleBudgetEnumerator(side, case['seed'], initial_fens=inputs['roots'])
        engine.enumerator = controller.enum
        controller.enum.advance(time.monotonic()+.1)
        assert controller.enum.native.finished() and controller.enum.size == len(inputs['roots'])
        before = dict(inputSha256=sha(feature), snapshot=controller.enum.snapshot.__dict__,
            rng=repr(engine.rng.getstate()), legal=legal)
        with patch.object(Path, 'read_text', portable_read):
            move, row = controller.play([], case['base'], case['increment'])
        save(out/'decision.json', row)
        assert runtime.prepare_king_guard is original_prepare and 'pick_move' not in vars(controller.strategy)
        assert row['source'] in ('search', 'search_checkpoint') and move.uci() in legal
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['snapshot'] == before['snapshot'] and row['endpoint'] == 0
        assert row['treeNodes'] <= (32768 if large else 8192)
        assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
        assert row['uci']['hardKills'] == 0
        assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
        solution = engine.last_solution
        policy = {m.uci():p for m,p in solution.strategy_at_root.items()}
        assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
        assert abs(sum(policy.values())-1) < 1e-6
        king = row['kingGuard'] or {}
        if early:
            assert king['completed'] and king['computedBeforeSearch']
            assert king['endpoint'] == 0 and king['digest'] == row['digest']
            assert king['output'] == move.uci()
            assert king['worlds'] == len(inputs['roots'])
            assert set(king['counts']) == set(legal)
            assert all(count[0] == len(inputs['roots']) for count in king['counts'].values())
            private_king = next(s for s,p in FowBoard(inputs['roots'][0]).piece_map().items() if p == chess.Piece(chess.KING, side))
            assert king['values'] == canonical_values(engine, solution.action_values_at_root,
                tuple(controller.history.legal_moves()), private_king)
        return dict(passed=True, arm=arm, seed=case['seed'], before=before,
            move=move.uci(), roots=row['roots'], seconds=row['decisionSeconds'], budgetSeconds=row['budgetSeconds'],
            kingComplete=bool(king.get('completed')), early=bool(king.get('computedBeforeSearch')),
            policy=policy, iterations=row['iterations'], nodes=row['treeNodes'],
            pendingUci=row['uci']['pending'], relativeEndpointOnly=True, strengthEvidence=False)
    finally:
        controller.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=['structural', 'decision'], required=True)
    parser.add_argument('--case', type=int)
    parser.add_argument('--arm', choices=['parent', 'large', 'early', 'both'])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    result = structural() if args.mode == 'structural' else decision(plan, plan['cases'][args.case], args.arm, args.output)
    save(args.output/'result.json', result)


if __name__ == '__main__':
    main()
