"""Actual combined adapter route, private inputs and whole-controller contracts."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def read(path):
    return json.loads(Path(path).read_text())


def run(plan, arm, index, output):
    build = ROOT/plan['build']/'parent'
    spec = plan['cases'][index]
    manifest = read(ROOT/plan['manifest'])
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    done = []

    def decision():
        import chess
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'], enabled=True)
        assert os.environ['FOW_EQ_SEED_ONCE'] == os.environ['FOW_EQ_CF_REACH'] == '1'
        assert os.environ.get('FOW_EQ_ARENA_TERMINAL') != '1'
        from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from fow_chess import engine_v2
        from referee import FowBoard, observation, fow_moves
        feature = read(ROOT/spec['feature'])
        if spec.get('privateProof'):
            proof = read(ROOT/spec['privateProof'])
            assert proof['passed'] and proof['privateInputsOnly']
            assert feature['rerootedCurrentSample']
            saved = next(c for c in proof['cases'] if c['id'] == feature['id'])
            assert hashlib.sha256((ROOT/spec['feature']).read_bytes()).hexdigest() == saved['sha256']
        else:
            assert feature['privateInputsOnly']
        side = feature['color'] == 'white'
        original = engine_v2.EngineV2._catastrophe_prune
        c = Controller(side, spec['seed'])
        engine = c.strategy._engine
        assert ('_catastrophe_prune' in vars(engine)) == (arm == 'on')
        try:
            for ply, text in enumerate(feature['observations']):
                if str(ply-1) in feature['ownMoves']:
                    c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([text])
            assert c.enum.digest == feature['originSnapshot']['digest']
            legal = sorted(m.uci() for m in c.history.legal_moves())
            for fen in feature['roots']:
                board = FowBoard(fen)
                assert board.turn == side and observation(board, side) == c.history.current
                assert sorted(m.uci() for m in fow_moves(board)) == legal
            c.enum = IdleBudgetEnumerator(side, spec['seed'], initial_fens=feature['roots'])
            engine.enumerator = c.enum
            c.enum.advance(time.monotonic()+1.)
            assert c.enum.native.finished() and c.enum.size == len(feature['roots'])
            before = dict(rng=repr(engine.rng.getstate()), snapshot=dict(c.enum.snapshot.__dict__))
            move, row = c.play([], spec['clock'], 2., fixed_iterations=spec['iterations'])
            (output.parent/'decision.json').write_text(json.dumps(row, indent=2)+'\n')
            audit_decision(row, c.history.current, feature['color']); audit_idle(row)
            assert row['source'] in ('search', 'search_checkpoint') and move in c.history.legal_moves()
            assert row['snapshot'] == before['snapshot']
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['kingGuard']['completed'] and c.enum.rescue_end is None
            assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
            assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
            assert row['uci']['hardKills'] == 0
            assert len(row['roots']) <= 32 and row['treeNodes'] <= 8192
            assert engine_v2.EngineV2._catastrophe_prune is original
            assert bool(row.get('catastropheShortcircuit', {}).get('enabled')) == (arm == 'on')
            if spec['iterations'] is not None:
                assert row['iterations'] == spec['iterations']
                assert not row['searchInterrupted'] and not row['guardIncomplete'] and not row['error']
            policy = {m.uci():p for m,p in engine.last_solution.strategy_at_root.items()}
            assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
            assert abs(sum(policy.values())-1.) < 1e-6
            fingerprint = {k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
            fingerprint.update(policy=policy, rng=repr(engine.rng.getstate()),
                risk=row['kingGuard']['counts'], values=row['kingGuard']['values'])
            done.append(dict(passed=True, arm=arm, before=before, fingerprint=fingerprint,
                decision=row, rerootedDiagnostic=True, strengthEvidence=False))
        finally:
            c.close()

    idle_adapter.main = decision
    runtime = output.parent/'runtime.json'
    runtime.write_text(json.dumps(dict(arms=dict(combined=dict(build=str(build.relative_to(ROOT)), combined=True)))))
    if arm == 'parent':
        from benchmarks.misty_seed_once import adapter
    else:
        from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as adapter
    sys.argv = [adapter.__file__, *(['--catastrophe-shortcircuit'] if arm == 'on' else []),
        '--seed-once', '--correctness-plan', str(runtime), '--correctness-arm', 'combined',
        *plan['baseFlags'], '--seed', str(spec['seed']), '--stockfish', manifest['stockfish']]
    adapter.main()
    assert len(done) == 1
    return done[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--arm', choices=('parent','off','on'), required=True)
    parser.add_argument('--index', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(read(args.plan), args.arm, args.index, args.output)
    args.output.write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    main()
