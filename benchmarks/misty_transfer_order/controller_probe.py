"""Exercise real observation transfer and complete decisions under turn clocks.

Fixed-work historical warm-up is reported separately. Only the final decision
is timed; its incoming own/opponent observations are processed inside play().
"""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def contracts():
    from benchmarks.misty_transfer_order import adapter
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as parent
    calls = []
    with patch.object(sys, 'argv', [adapter.__file__, '--seed', '123']), \
            patch.object(parent, 'main', lambda: calls.append(sys.argv.copy())):
        adapter.main()
    assert calls == [[parent.__file__, '--seed', '123']]
    with patch.object(sys, 'argv', [adapter.__file__, '--seeded-transfer']):
        try:
            adapter.main()
        except ValueError:
            pass
        else:
            raise AssertionError('Incomplete parent accepted')
    return dict(passed=True, defaultOffDelegatesUnchanged=True, missingParentRejected=True)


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
        from benchmarks.misty_idle_budget.policy import Controller
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from benchmarks.misty_hidden_captor.integration import portable_read
        from referee import FowBoard, observation
        data = read(ROOT/spec['private'])
        side = data['side'] == 'white'
        assert spec['ply'] >= 2 and 'clock' in data['events'][spec['ply']]
        controller = Controller(side, spec['seed'])
        engine = controller.strategy._engine
        ordering = getattr(controller.enum.native, 'transfer_order_stats', lambda: (False, 0))
        assert ordering()[0] == (arm == 'on')
        assert controller.strategy._i_sample_size == 32
        checkpoints = []
        try:
            warm_started = time.monotonic()
            warm_steps = 0
            for event in data['events'][:spec['ply']-1]:
                if 'ownMove' in event:
                    controller.own = chess.Move.from_uci(event['ownMove'])
                controller.accept([event['observation']])
                if 'clock' not in event:
                    continue
                work = 0
                while work < plan['warmWorkPerDecision'] and not controller.enum.native.finished():
                    steps = min(4096, plan['warmWorkPerDecision']-work)
                    n = controller.enum.native.advance(1., steps)
                    assert n == steps or controller.enum.native.finished()
                    work += n
                warm_steps += work
            warm_seconds = time.monotonic()-warm_started
            assert controller.history.ply == spec['ply']-2
            before = dict(endpoint=controller.enum.native.endpoint(), digest=controller.enum.digest,
                stats=list(controller.enum.native.stats()), rng=repr(engine.rng.getstate()),
                ordering=list(ordering()), warmSteps=warm_steps)
            own, opp = data['events'][spec['ply']-1:spec['ply']+1]
            assert set(own) == {'observation', 'ownMove'} and set(opp) == {'observation', 'clock'}
            controller.own = chess.Move.from_uci(own['ownMove'])
            original_checkpoint = runtime.checkpoint

            def checkpoint(solution):
                original_checkpoint(solution)
                if not checkpoints:
                    checkpoints.append(time.monotonic()-started)

            started = time.monotonic()
            with patch.object(runtime, 'checkpoint', checkpoint), patch.object(Path, 'read_text', portable_read):
                move, row = controller.play([own['observation'], opp['observation']], spec['clock'], 2.,
                    fixed_iterations=spec['iterations'])
            elapsed = time.monotonic()-started
            save(out/'decision.json', row)
            audit_decision(row, controller.history.current, data['side'])
            audit_idle(row)
            assert controller.history.ply == spec['ply']
            assert controller.history.current == opp['observation']
            assert move in controller.history.legal_moves()
            assert row['budgetSeconds'] == runtime.budget(spec['clock'], 2.)
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert elapsed <= row['budgetSeconds']+.15
            assert row['uci']['hardKills'] == 0
            assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
            assert row['treeNodes'] <= 8192 and len(row['roots']) <= min(32, row['currentWorlds'])
            assert row['catastropheShortcircuit']['enabled']
            if row['error'] is not None:
                assert row['source'] in ('emergency', 'search_checkpoint')
                assert not row['error'].startswith('search integrity:')
            for fen in row['roots']:
                board = FowBoard(fen)
                assert board.turn == side and observation(board, side) == controller.history.current
            policy = {}
            if row['source'] in ('search', 'search_checkpoint'):
                policy = {m.uci(): p for m, p in engine.last_solution.strategy_at_root.items()}
                assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
                assert abs(sum(policy.values())-1.) < 1e-6
                assert len(row['roots']) == min(32, row['currentWorlds']) and checkpoints
            if spec['iterations'] is not None:
                assert row['iterations'] == spec['iterations'] and not row['searchInterrupted']
                assert row['enumerationComplete'] and not row['truncated']
            fingerprint = {k:row[k] for k in ('move', 'roots', 'iterations', 'treeNodes', 'endpoint', 'digest')}
            king = row['kingGuard']
            fingerprint.update(policy=policy, rng=repr(engine.rng.getstate()),
                kingGuard={k:v for k,v in king.items() if k != 'seconds'} if king else None)
            done.append(dict(passed=True, arm=arm, case=spec['id'], before=before,
                warmSeconds=warm_seconds, measuredTurnSeconds=elapsed, fingerprint=fingerprint,
                decision=row, orderingAfter=list(ordering()),
                reorderedThisTurn=ordering()[1]-before['ordering'][1],
                firstCheckpointSeconds=checkpoints[0] if checkpoints else None,
                privateHistoryOnly=True, rerooted=False, newGames=0, strengthEvidence=False))
        finally:
            controller.close()

    idle_adapter.main = play
    config = out/'runtime.json'
    build = plan['parentBuild'] if arm == 'parent' else plan['build']
    save(config, dict(arms=dict(combined=dict(build=build, combined=True))))
    if arm == 'parent':
        from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as adapter
    else:
        from benchmarks.misty_transfer_order import adapter
    sys.argv = [adapter.__file__, *(['--seeded-transfer'] if arm == 'on' else []),
        '--correctness-plan', str(config), '--correctness-arm', 'combined',
        *plan['baseFlags'], '--seed', str(spec['seed']), '--stockfish', manifest['stockfish']]
    adapter.main()
    assert len(done) == 1
    return done[0]


def prepare(plan, output):
    build = ROOT/plan['build']
    build.mkdir(parents=True, exist_ok=False)
    source = ROOT/plan['parentBuild']/'source/src'
    shutil.copytree(source, build/'source/src', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    native = ROOT/plan['candidateNative']
    shutil.copytree(native, build/'native', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    hashes = {str(p.relative_to(ROOT)):sha(p) for p in build.rglob('*') if p.is_file()}
    for relative, digest in hashes.items():
        part = Path(relative).relative_to(plan['build'])
        original = source/part.relative_to('source/src') if part.parts[0] == 'source' else native/part.relative_to('native')
        assert sha(original) == digest
    save(output, dict(passed=True, hashes=hashes, sourceUnchanged=True, nativeUnchanged=True,
        note='Packaging copies the already tested native module and unchanged Python parent; no rebuild.'))
    return hashes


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
        review = read(ROOT/plan['prerequisite'])
        assert review['passed'] and review['gatePassed']
        hashes = prepare(plan, job.out/'installation-manifest.json')

        def run(label, mode, *extra):
            for path, digest in hashes.items():
                assert sha(ROOT/path) == digest
            folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--mode', mode, '--output', job.out/label, *extra], plan['processSeconds'])
            return read(folder/'result.json')

        run('contracts', 'contracts')
        groups = []
        for i, spec in enumerate(plan['cases']):
            arms = ('parent', 'off') if spec['kind'] == 'parity' else (('parent', 'on') if i % 2 == 0 else ('on', 'parent'))
            rows = {arm:run(f'case-{i}-{arm}', 'decision', '--arm', arm, '--index', i) for arm in arms}
            if 'off' in rows:
                assert rows['off']['before'] == rows['parent']['before']
                assert rows['off']['fingerprint'] == rows['parent']['fingerprint']
            groups.append(dict(case=spec, arms=rows))
        timed = [g for g in groups if g['case']['kind'] == 'timed']
        normal = [g for g in timed if g['case']['clock'] == 180]
        nonempty = {a:sum(g['arms'][a]['decision']['source'] == 'emergency'
            and g['arms'][a]['decision']['currentWorlds'] > 0 for g in timed) for a in ('parent','on')}
        activated = sum(g['arms']['on']['reorderedThisTurn'] > 0 for g in timed)
        usable = all(g['arms']['on']['decision']['source'] in ('search','search_checkpoint')
            and g['arms']['on']['firstCheckpointSeconds'] is not None for g in normal)
        passed = usable and nonempty['on'] == 0 and activated == len(timed)
        for path, digest in hashes.items():
            assert sha(ROOT/path) == digest
        save(job.out/'gate.json', dict(passed=passed, engineeringPassed=True, defaultOffParity=True,
            normalUsable=usable, timingCases=len(timed), activatedCases=activated,
            nonemptyEmergencies=nonempty, cases=groups, newGames=0, strengthEvidence=False,
            defaultChanged=False, protocolSha256=sha(args.plan),
            next='Independent closed controller review, then separately registered safety only on pass. No automatic games.'))


if __name__ == '__main__':
    main()
