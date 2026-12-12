"""Scheduling factorial gates fresh local wire safety; never auto-launch strength."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def wire(plan, spec, out):
    from referee import run_match
    from benchmarks.misty_deep_refinement.adapter import REQUIRED
    from benchmarks.misty_tree_capacity.safety import audit
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    paths = [out/'candidate.jsonl', out/'parent.jsonl']
    commands = []
    for index, path in enumerate(paths):
        commands.append([manifest['pythonPath'], str(ROOT/'benchmarks/misty_capacity_early/adapter.py'),
            '--early-king-guard', *(['--large-tree', '--source', str(ROOT/plan['overlay'])] if index == 0 else []),
            '--local-portable', *REQUIRED, '--seed', str(spec['seed']+1000000*index),
            '--stockfish', manifest['stockfish'], '--metrics', str(path)])
    ordered = commands if spec['color'] == 'white' else commands[::-1]
    save(out/'commands.json', ordered)
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'])
    save(out/'replay.json', replay)
    assert not replay.get('failedSide') and replay['result'] != '*', replay['reason']
    rows = [[json.loads(s) for s in path.read_text().splitlines()] for path in paths]
    sides = [spec['color'], 'black' if spec['color']=='white' else 'white']
    startup = audit(replay, dict(zip(sides, rows)), dict(zip(sides, [32768, 8192])), spec)
    for group in rows:
        for row in group:
            if row['source'] not in ('book', 'emergency'):
                assert row['kingGuard']['completed'] and row['kingGuard']['computedBeforeSearch']
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
    activated = sum(row['treeNodes'] > 8192 for row in rows[0])
    if spec['stage'] == 'normal':
        assert activated > 0
    return dict(passed=True, result=replay['result'], reason=replay['reason'], plies=len(replay['frames'])-1,
        decisions=[len(group) for group in rows], startup=startup, candidateLargeTrees=activated,
        completeEarlyScans=[sum(bool(r.get('kingGuard')) and r['kingGuard'].get('completed') and
            r['kingGuard'].get('computedBeforeSearch',False) for r in group) for group in rows],
        emergencies=[sum(r['source']=='emergency' for r in group) for group in rows],
        incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in group) for group in rows], strengthEvidence=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--wire-index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.wire_index is not None:
        save(args.output/'result.json', wire(plan, plan['games'][args.wire_index], args.output))
        return
    with locked_job(args.plan) as job:
        overlay = json.loads((ROOT/plan['overlayManifest']).read_text())
        def verify():
            for path, digest in overlay['hashes'].items():
                assert sha(path) == digest, path
        verify()
        probe = [job.runtime['pythonPath'], ROOT/'benchmarks/misty_capacity_early/probe.py', '--plan', args.plan.resolve()]
        folder = job.run('structural', [*probe, '--mode', 'structural', '--output', job.out/'structural'], 30)
        assert json.loads((folder/'result.json').read_text())['passed']
        groups = []
        arms = ['parent', 'large', 'early', 'both']
        for index, case in enumerate(plan['cases']):
            results = {}
            for arm in arms[index % 4:] + arms[:index % 4]:
                verify()
                label = f'case-{index}-{arm}'
                folder = job.run(label, [*probe, '--mode', 'decision', '--case', index, '--arm', arm, '--output', job.out/label], 45)
                row = json.loads((folder/'result.json').read_text())
                assert row['passed']
                results[arm] = row
            assert all(r['before'] == results['parent']['before'] for r in results.values())
            assert all(r['roots'] == results['parent']['roots'] for r in results.values())
            groups.append(dict(case=case, arms={a:{k:r[k] for k in ('move','kingComplete','early','seconds','budgetSeconds','nodes','iterations','pendingUci')} for a,r in results.items()}))
        checks = dict(allEarlyComplete=all(g['arms'][a]['kingComplete'] and g['arms'][a]['early'] for g in groups for a in ('early','both')),
            repairedActualMiss=any(not g['arms']['large']['kingComplete'] and g['arms']['both']['kingComplete'] for g in groups))
        save(job.out/'mechanism-gate.json', dict(passed=all(checks.values()), checks=checks, groups=groups, strengthEvidence=False))
        if not all(checks.values()):
            save(job.out/'gate.json', dict(passed=False, reason='scheduling mechanism gate', checks=checks, strengthEvidence=False))
            return
        games = []
        for index, spec in enumerate(plan['games']):
            verify()
            label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--wire-index', index, '--output', job.out/label], spec['wallSeconds'])
            result = json.loads((folder/'result.json').read_text())
            assert result['passed']
            games.append(dict(spec=spec, result=result))
            print(json.dumps(games[-1]), flush=True)
        verify()
        save(job.out/'gate.json', dict(passed=True, games=games, groups=groups,
            processes=len(job.state['attempts']), sourcePins=len(plan['hashes']),
            completedAt=datetime.now(timezone.utc).isoformat(), strengthEvidence=False, linuxValidated=False,
            next='Independent Linux preflight after remote source lock is released; then preregistered strength screen. No default change.'))


if __name__ == '__main__':
    main()
