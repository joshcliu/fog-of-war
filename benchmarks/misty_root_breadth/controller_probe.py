"""Equal-budget root initialization diagnostic on archived private histories."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def contracts():
    from benchmarks.misty_root_breadth import adapter
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as parent
    calls = []
    with patch.object(sys, 'argv', [adapter.__file__, '--seed', '123']), \
            patch.object(parent, 'main', lambda: calls.append(sys.argv.copy())):
        adapter.main()
    assert calls == [[parent.__file__, '--seed', '123']]
    with patch.object(sys, 'argv', [adapter.__file__, '--search-roots128']):
        try:
            adapter.main()
        except ValueError:
            pass
        else:
            raise AssertionError('Incomplete parent accepted')
    return dict(passed=True, defaultOffDelegatesUnchanged=True,
                missingParentRejected=True)


def decision(plan, arm, spec, out):
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    manifest = read(ROOT/plan['manifest'])
    done = []

    def play():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'], enabled=True)
        assert os.environ['FOW_EQ_SEED_ONCE'] == os.environ['FOW_EQ_CF_REACH'] == '1'
        assert os.environ.get('FOW_EQ_EXPANSION_STATS') != '1'
        import chess
        import fow_bounded as runtime
        from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from benchmarks.misty_hidden_captor.integration import portable_read
        from referee import FowBoard, observation, fow_moves
        feature = read(ROOT/spec['feature'])
        proof = read(ROOT/spec['privateProof'])
        record = next(c for c in proof['cases'] if c['id'] == feature['id'])
        assert proof['passed'] and proof['privateInputsOnly']
        assert record['sha256'] == sha(ROOT/spec['feature'])
        assert feature['rerootedCurrentSample']
        side = feature['color'] == 'white'
        controller = Controller(side, spec['seed'])
        engine = controller.strategy._engine
        expected_roots = 128 if arm == 'on' else 32
        assert controller.strategy._i_sample_size == expected_roots
        try:
            for ply, text in enumerate(feature['observations']):
                if str(ply-1) in feature['ownMoves']:
                    controller.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                controller.accept([text])
            assert controller.enum.digest == feature['originSnapshot']['digest']
            legal = sorted(m.uci() for m in controller.history.legal_moves())
            for fen in feature['roots']:
                board = FowBoard(fen)
                assert board.turn == side
                assert observation(board, side) == controller.history.current
                assert sorted(m.uci() for m in fow_moves(board)) == legal
            controller.enum = IdleBudgetEnumerator(side, spec['seed'], initial_fens=feature['roots'])
            engine.enumerator = controller.enum
            controller.enum.advance(time.monotonic()+1.)
            assert controller.enum.native.finished()
            assert controller.enum.size == len(feature['roots'])
            before = dict(snapshot=dict(controller.enum.snapshot.__dict__),
                          rng=repr(engine.rng.getstate()))
            root_ids = set()
            expanded_roots = set()
            checkpoints = []
            original_get = runtime.EqProxy.__getattr__
            original_checkpoint = runtime.checkpoint

            def traced_get(proxy, name):
                fn = original_get(proxy, name)
                if name not in ('add_root_from_fen', 'expand_node'):
                    return fn

                def traced(*args, **kwargs):
                    value = fn(*args, **kwargs)
                    if name == 'add_root_from_fen':
                        root_ids.add(value)
                    elif args[0] in root_ids:
                        expanded_roots.add(args[0])
                    return value
                return traced

            def checkpoint(solution):
                original_checkpoint(solution)
                if not checkpoints:
                    checkpoints.append(dict(seconds=time.monotonic()-started,
                        allocatedRoots=len(root_ids), expandedRoots=len(expanded_roots)))

            started = time.monotonic()
            with patch.object(runtime.EqProxy, '__getattr__', traced_get), \
                    patch.object(runtime, 'checkpoint', checkpoint), \
                    patch.object(Path, 'read_text', portable_read):
                move, row = controller.play([], spec['clock'], 2., fixed_iterations=spec['iterations'])
            save(out/'decision.json', row)
            audit_decision(row, controller.history.current, feature['color'])
            audit_idle(row)
            assert move in controller.history.legal_moves()
            assert row['snapshot'] == before['snapshot']
            assert row['budgetSeconds'] == runtime.budget(spec['clock'], 2.)
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['uci']['hardKills'] == 0
            assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
            assert row['treeNodes'] <= 8192 and len(row['roots']) <= expected_roots
            assert row['catastropheShortcircuit']['enabled']
            assert row['source'] in ('search', 'search_checkpoint', 'emergency', 'book')
            # A bounded stop before the first policy is a measured mechanism
            # failure; preserve it rather than treating it as a lost process.
            assert row['error'] is None or row['source'] in ('emergency', 'search_checkpoint')
            if row['error'] is not None:
                assert not row['error'].startswith('search integrity:')
            policy = {}
            if row['source'] in ('search', 'search_checkpoint'):
                policy = {m.uci(): p for m, p in engine.last_solution.strategy_at_root.items()}
                assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
                assert abs(sum(policy.values())-1.) < 1e-6
                assert len(row['roots']) == min(expected_roots, len(feature['roots']))
                assert checkpoints
            if spec['iterations'] is not None:
                assert row['iterations'] == spec['iterations'] and not row['searchInterrupted']
            fingerprint = {k: row[k] for k in ('move', 'roots', 'iterations', 'treeNodes', 'endpoint', 'digest')}
            king = row['kingGuard']
            fingerprint.update(policy=policy, rng=repr(engine.rng.getstate()),
                kingGuard={k: v for k, v in king.items() if k != 'seconds'} if king else None)
            done.append(dict(passed=True, arm=arm, case=spec['id'], before=before,
                fingerprint=fingerprint, decision=row, allocatedRoots=len(root_ids),
                expandedRoots=len(expanded_roots), firstCheckpoint=checkpoints[0] if checkpoints else None,
                privatePoolWorlds=len(feature['roots']), configuredRoots=expected_roots,
                rerootedPrivateDiagnostic=True, strengthEvidence=False))
        finally:
            controller.close()

    idle_adapter.main = play
    config = out/'runtime.json'
    save(config, dict(arms=dict(combined=dict(build=plan['build'], combined=True))))
    if arm == 'parent':
        from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as adapter
    else:
        from benchmarks.misty_root_breadth import adapter
    sys.argv = [adapter.__file__, *(['--search-roots128'] if arm == 'on' else []),
        '--correctness-plan', str(config), '--correctness-arm', 'combined',
        *plan['baseFlags'], '--seed', str(spec['seed']), '--stockfish', manifest['stockfish']]
    adapter.main()
    assert len(done) == 1
    return done[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=('contracts', 'decision'))
    parser.add_argument('--arm', choices=('parent', 'off', 'on'))
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.mode:
        result = contracts() if args.mode == 'contracts' else decision(plan, args.arm, plan['cases'][args.index], args.output)
        save(args.output/'result.json', result)
        return
    with locked_job(args.plan) as job:
        coverage = read(ROOT/plan['prerequisite'])
        assert coverage['integrityPassed'] and coverage['selected'] == 'uniform128'

        def run(label, mode, *extra):
            folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--mode', mode, '--output', job.out/label, *extra], plan['processSeconds'])
            return read(folder/'result.json')

        run('contracts', 'contracts')
        groups = []
        for i, spec in enumerate(plan['cases']):
            arms = ('parent', 'off') if spec['kind'] == 'parity' else (('parent', 'on') if i % 2 == 0 else ('on', 'parent'))
            rows = {arm: run(f'case-{i}-{arm}', 'decision', '--arm', arm, '--index', i) for arm in arms}
            assert all(r['before'] == rows['parent']['before'] for r in rows.values())
            if 'off' in rows:
                assert rows['off']['fingerprint'] == rows['parent']['fingerprint']
            groups.append(dict(case=spec, arms=rows))
        timed = [g for g in groups if g['case']['kind'] == 'timed']
        expanded = sum(len(g['arms']['on']['decision']['roots']) > len(g['arms']['parent']['decision']['roots']) for g in timed)
        emergencies = {arm: sum(g['arms'][arm]['decision']['source'] == 'emergency' for g in timed) for arm in ('parent', 'on')}
        usable = all(g['arms']['on']['decision']['source'] in ('search', 'search_checkpoint')
                     and g['arms']['on']['firstCheckpoint'] is not None for g in timed)
        passed = usable and expanded >= 2 and emergencies['on'] == 0
        save(job.out/'gate.json', dict(passed=passed, engineeringPassed=True, defaultOffParity=True,
            timingCases=len(timed), expandedRootCases=expanded, emergencies=emergencies,
            cases=groups, newGames=0, strengthEvidence=False, defaultChanged=False,
            protocolSha256=sha(args.plan),
            next='Only a passing full-controller budget gate admits separately registered safety games. No automatic games, retuning, or promotion.'))


if __name__ == '__main__':
    main()
