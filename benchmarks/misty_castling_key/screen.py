"""Fresh Mac screen of the unchanged safety-tested native solver correction."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.local_screen import schedule, summarize, contracts


def read(path):
    return json.loads(Path(path).read_text())


def game(plan, spec, out):
    from referee import run_match
    from benchmarks.misty_tree_capacity.safety import audit
    runtime = read(ROOT/plan['manifest'])
    commands = []
    for i, role in enumerate(('candidate', 'parent')):
        commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_counterfactual_repair/adapter.py'),
            *(['--reach'] if i == 0 else []), '--build', str(ROOT/plan['build']),
            '--runtime', str(ROOT/plan['manifest']), '--identity', str(ROOT/plan['candidateManifest']),
            '--identity-output', str(out/(role+'-identity.json')), '--bounded', '--king-guard',
            '--deadline-contract', '--seed', str(spec['seed']+1000000*i),
            '--stockfish', runtime['stockfish'], '--metrics', str(out/(role+'.jsonl'))])
    ordered = commands if spec['color'] == 'white' else commands[::-1]
    names = ['Misty corrected regret and private castling (Mac)', 'Frozen Misty Idle Budget (Mac)']
    if spec['color'] == 'black':
        names.reverse()
    save(out/'commands.json', ordered)
    started = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'],
        max_plies=spec['maxPlies'], white_name=names[0], black_name=names[1])
    save(out/'replay.json', replay)
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(
        result == ('1-0' if spec['color'] == 'white' else '0-1'))
    summary = dict(seed=spec['seed'], color=spec['color'], stage='screen', result=result, score=score,
        failure=replay.get('failedSide'), reason=replay['reason'], plies=len(replay['frames'])-1,
        seconds=time.monotonic()-started, strengthEvidence=True, evidenceHost='macOS', linuxValidated=False)
    save(out/'summary.json', summary)
    checked = dict(passed=False, errors=[], summary=summary)
    try:
        rows = [[json.loads(line) for line in (out/(role+'.jsonl')).read_text().splitlines()]
                for role in ('candidate', 'parent')]
        sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
        startup = audit(replay, dict(zip(sides, rows)), dict.fromkeys(sides, 8192), spec)
        for i, group in enumerate(rows):
            identity = read(out/(('candidate' if i == 0 else 'parent')+'-identity.json'))
            pins = read(ROOT/plan['candidateManifest'])['hashes'] if i == 0 else runtime['nativeModuleHashes']
            assert identity['enabled'] == (i == 0) and not identity['defaultChanged']
            assert pins[identity['nativePath']] == identity['nativeSha256'] == sha(identity['nativePath'])
            assert identity['solverSha256'] == sha(identity['solverPath'])
            if i == 0:
                assert pins[identity['solverPath']] == identity['solverSha256']
            else:
                assert Path(identity['solverPath']) == ROOT/'.build/misty-macos-descendant-diagnostic-v1/source/src/fow_chess/cfr/gt_cfr.py'
            assert group and sum(r['counterfactualReach']['calls'] for r in group) > 0
            for row in group:
                assert row['error'] is None and row['virtualBytes'] == 0
                assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
                assert 'timingProfile' not in row and 'lazyMaterial' not in row
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                cf = row['counterfactualReach']
                assert cf['enabled'] == (i == 0) and 0 <= cf['maxCallSeconds'] <= .1
                assert cf['reachCalls'] == (cf['calls'] if i == 0 else 0)
        checked.update(passed=True, startup=startup, decisions=[len(g) for g in rows],
            emergencies=[sum(r['source'] == 'emergency' for r in g) for g in rows],
            maxTreeNodes=[max(r['treeNodes'] for r in g) for g in rows],
            maxKingWorlds=[max((r.get('kingGuard') or {}).get('worlds', 0) for r in g) for g in rows],
            maxNativeCall=[max(r['counterfactualReach']['maxCallSeconds'] for r in g) for g in rows],
            nativeCalls=[sum(r['counterfactualReach']['calls'] for r in g) for g in rows],
            incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in g) for g in rows],
            sideByRole=dict(zip(('candidate', 'parent'), sides)), ordinaryPrivateHistory=True,
            rerooted=False, strengthEvidence=True, linuxValidated=False)
    except (AssertionError, KeyError, ValueError, TypeError, OSError) as exc:
        checked['errors'].append(repr(exc))
    save(out/'audit.json', checked)
    assert checked['passed'], 'Failed game preserved: '+repr(checked['errors'])
    return checked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int)
    parser.add_argument('--contracts', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    specs = schedule(plan)
    if args.contracts:
        save(args.output/'result.json', contracts(plan, args.output))
        return
    if args.index is not None:
        save(args.output/'result.json', game(plan, specs[args.index], args.output))
        return
    assert sys.platform == 'darwin'
    assert read(ROOT/plan['safetyProgress'])['status'] == 'completed'
    assert all(read(ROOT/path)['passed'] for path in plan['prerequisites'])
    with locked_job(args.plan) as job:
        for name, digest in read(ROOT/plan['candidateManifest'])['hashes'].items():
            assert sha(name) == digest, name
        save(job.out/'candidate-identity.json', dict(protocolSha256=sha(args.plan),
            sourcePins=plan['hashes'], candidateManifestSha256=sha(ROOT/plan['candidateManifest']),
            defaultChanged=False, linuxValidated=False))
        job.run('contracts', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
            '--contracts', '--output', job.out/'contracts'], 60)
        assert read(job.out/'contracts/result.json')['passed']
        for i, spec in enumerate(specs):
            label = f"screen-{spec['seed']}-{spec['color']}"
            job.record(activeGame=spec)
            try:
                job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                    '--index', i, '--output', job.out/label], spec['wallSeconds'])
            finally:
                total = summarize(job.out, specs, job.state['attempts'][1:])
                save(job.out/'screen-summary.json', total)
                job.record(completedGames=total['completedGames'], points=total['points'],
                    technicalFailures=total['technicalFailures'], activeGame=None)
            assert total['cleanAudits']
            print(json.dumps({k:total[k] for k in ('completedGames','points','wins','draws','losses','partial')}), flush=True)
        assert not total['partial']
        save(job.out/'gate.json', dict(passed=total['passed'], summary=total,
            sourcePins=len(plan['hashes']), protocolSha256=sha(args.plan),
            completedAt=datetime.now(timezone.utc).isoformat(), strengthEvidence=True,
            evidenceHost='macOS', linuxValidated=False, goalComplete=False, promotion=False,
            next='Independent terminal audit; Linux revalidation with fresh seeds if locally useful. No automatic promotion.'))


if __name__ == '__main__':
    main()
