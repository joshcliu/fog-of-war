# V2: capture every private decision, including early-ending games. V1 is preserved.
"""Six fresh capped games for observation-prior diagnostics, with no learned play."""
import argparse
import json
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


def parity(plan, seed, mode):
    from benchmarks.private_move_prior.collection_wire_v2 import prepare, controller_class, capture
    prepare(plan)
    import chess
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    cls = Controller if mode == 'parent' else controller_class(seed, mode == 'on')
    controller = cls(False, seed)
    try:
        for event in read(ROOT/plan['parityCase'])['events'][:4]:
            if event['kind'] == 'own':
                controller.own = chess.Move.from_uci(event['ownMove'])
            controller.accept([event['observation']])
        controller.enum.advance(time.monotonic()+3.)
        assert controller.enum.size == 302 and controller.enum.native.finished()
        with patch.object(Path, 'read_text', portable_read):
            move, row = controller.play([], 180., 2., fixed_iterations=8)
        assert row['source'] == 'search' and row['iterations'] == 8
        engine = controller.strategy._engine
        if mode == 'on':
            first, second = capture(controller, seed, row), capture(controller, seed, row)
            assert first['roots'] == second['roots'] and first['snapshot'] == second['snapshot']
        assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
        return dict(passed=True, mode=mode, seed=seed, fingerprint=dict(move=move.uci(),
            roots=row['roots'], iterations=row['iterations'], treeNodes=row['treeNodes'],
            rng=repr(engine.rng.getstate()), snapshot=row['snapshot'],
            policy={m.uci(): v for m, v in engine.last_solution.strategy_at_root.items()},
            risk=row['kingGuard']['counts'], values=row['kingGuard']['values']))
    finally:
        controller.close()


def match(plan, spec, out, plan_path):
    from referee import run_match
    from benchmarks.private_move_prior.collection_audit_v2 import audit
    manifest = read(ROOT/plan['manifest']); commands = []; sides = {}
    for index, role in enumerate(('observer', 'opponent')):
        seed = spec['seed']+index*1000000
        side = spec['color'] if index == 0 else ('black' if spec['color'] == 'white' else 'white')
        if index == 0 or spec['opponent'] == 'misty':
            command = [manifest['pythonPath'], ROOT/'benchmarks/private_move_prior/collection_wire_v2.py',
                '--collection-plan', plan_path.resolve(), '--identity-output', out/(role+'-identity.json'),
                '--bounded', '--king-guard', '--deadline-contract', '--seed', seed,
                '--stockfish', manifest['stockfish'], '--metrics', out/(role+'.jsonl')]
            sides[side] = role
        else:
            command = [manifest['pythonPath'], '-u', ROOT/plan['opponents'][spec['opponent']], '--seed', seed]
        commands.append([str(v) for v in command])
    if spec['color'] == 'black':
        commands.reverse()
    save(out/'commands.json', commands)
    start = time.monotonic()
    replay = run_match(*commands, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'])
    save(out/'replay.json', replay)
    save(out/'summary.json', dict(spec, result=replay['result'], reason=replay['reason'],
        failure=replay.get('failedSide'), plies=len(replay['frames'])-1, seconds=time.monotonic()-start,
        strengthEvidence=False, purpose='prospective diagnostic data; capped fixed-work play', host='macOS'))
    result = audit(plan, spec, out, sides)
    save(out/'audit.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--phase'); parser.add_argument('--index', type=int)
    parser.add_argument('--seed', type=int); parser.add_argument('--mode')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and plan['purpose'] == 'prospective-private-belief-collection'
    if args.phase:
        value = parity(plan, args.seed, args.mode) if args.phase == 'parity' else match(plan, plan['games'][args.index], args.output, args.plan)
        save(args.output/'result.json', value)
        return
    assert len(plan['games']) == 6 and len({(g['seed'], g['color']) for g in plan['games']}) == 6
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str, [ROOT/plan['native'], ROOT/plan['source']/'src', ROOT, ROOT/'vendor/mit-starter'])),
                       OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')
        base = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve()]
        for seed in plan['paritySeeds']:
            values = []
            for mode in ('parent', 'off', 'on'):
                name = f'parity-{seed}-{mode}'; folder = job.out/name
                job.run(name, [*base, '--phase', 'parity', '--seed', seed, '--mode', mode, '--output', folder], 60)
                values.append(read(folder/'result.json'))
            assert all(v['passed'] and v['fingerprint'] == values[0]['fingerprint'] for v in values)
        save(job.out/'parity-gate.json', dict(passed=True, seeds=plan['paritySeeds'], modelCalls=0))
        results = []
        for index, spec in enumerate(plan['games']):
            name = f"game-{spec['seed']}-{spec['color']}"; folder = job.out/name
            job.record(activeGame=spec)
            try:
                job.run(name, [*base, '--phase', 'game', '--index', index, '--output', folder], 750)
            finally:
                closed = [read(p) for p in sorted(job.out.glob('game-*/summary.json'))]
                save(job.out/'closed-games.json', closed)
                job.record(completedGames=len(closed), failures=sum(bool(g['failure']) for g in closed))
            results.append(dict(spec=spec, audit=read(folder/'audit.json')))
        target_count = sum(s['targetObservations'] for r in results for s in r['audit']['streams'])
        checks = dict(sixGames=len(results) == 6, clean=all(r['audit']['passed'] for r in results),
            minimumTargets=target_count >= 24,
            eachStyle=all(sum(s['targetObservations'] for r in results if r['spec']['opponent'] == style
                for s in r['audit']['streams']) >= 4 for style in ('misty', 'random-legal', 'capture-first')))
        save(job.out/'gate.json', dict(passed=all(checks.values()), checks=checks, results=results,
            targetObservations=target_count, protocolSha256=sha(args.plan), strengthEvidence=False,
            modelCalls=0, modelIntegrated=False, defaultChanged=False, automaticFollowup=False,
            next='CPU latency qualification and separately registered sealed observation forecast review; no automatic learned games.'))
        job.record(activeGame=None, collectionPassed=all(checks.values()), targetObservations=target_count)


if __name__ == '__main__':
    main()
