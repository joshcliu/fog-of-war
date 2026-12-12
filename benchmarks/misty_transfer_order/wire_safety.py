"""Eight registered private-wire safety games; no automatic strength tests."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def check(replay, rows, spec):
    from benchmarks.misty_tree_capacity.safety import audit
    from benchmarks.misty_capacity_early.terminal_review import replay_truth
    sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
    replay_truth(replay, spec)
    startup = audit(replay, dict(zip(sides, rows)), dict.fromkeys(sides, 8192), spec)
    for i, group in enumerate(rows):
        assert group
        cap = 32
        for row in group:
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert row['virtualBytes'] == 0 and row['currentWorlds'] <= 262144
            assert len(row['roots']) <= min(cap, row['currentWorlds'])
            assert row['catastropheShortcircuit']['enabled']
            order = row['seededTransfer']
            assert order['enabled'] == (i == 0)
            assert 0 <= order['reorderedBefore'] <= order['reorderedAfter']
            assert order['reorderedThisTurn'] == order['reorderedAfter']-order['reorderedBefore']
            if i == 1:
                assert order['reorderedAfter'] == 0
            if row['error'] is not None:
                assert row['source'] in ('emergency', 'search_checkpoint')
                assert not row['error'].startswith('search integrity:')
            if row['source'] in ('search', 'search_checkpoint'):
                assert len(row['roots']) == min(cap, row['currentWorlds'])
    activated = sum(row['seededTransfer']['reorderedThisTurn'] > 0 for row in rows[0])
    nonempty_emergencies = [sum(row['source'] == 'emergency' and row['currentWorlds'] > 0 for row in group) for group in rows]
    return dict(passed=True, startup=startup, decisions=[len(g) for g in rows],
        reorderedTransferDecisions=activated, nonemptyEmergencies=nonempty_emergencies,
        emergencies=[sum(row['source'] == 'emergency' for row in group) for group in rows],
        incompleteOptionalGuards=[sum(row['guardIncomplete'] for row in group) for group in rows],
        ordinaryPrivateHistory=True, rerooted=False, strengthEvidence=False)


def wire(plan, spec, out):
    from referee import run_match
    runtime = read(ROOT/plan['manifest'])
    paths = [out/'candidate.jsonl', out/'parent.jsonl']
    commands = []
    for i, arm in enumerate(('candidate', 'parent')):
        config = out/(arm+'-runtime.json')
        save(config, dict(arms=dict(combined=dict(build=plan['build'] if i == 0 else plan['parentBuild'], combined=True))))
        commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_transfer_order/local_wire.py'),
            *(['--seeded-transfer'] if i == 0 else []), '--correctness-plan', str(config),
            '--correctness-arm', 'combined', *plan['baseFlags'], '--seed', str(spec['seed']+1000000*i),
            '--stockfish', runtime['stockfish'], '--metrics', str(paths[i])])
    ordered = commands if spec['color'] == 'white' else commands[::-1]
    names = ['Seeded transfer (Mac safety)', 'Combined shortcut parent (Mac safety)']
    if spec['color'] == 'black':
        names.reverse()
    save(out/'commands.json', ordered)
    started = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'],
        max_plies=spec['maxPlies'], white_name=names[0], black_name=names[1])
    save(out/'replay.json', replay)
    rows = [[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else [] for path in paths]
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if spec['color'] == 'white' else '0-1'))
    summary = dict(seed=spec['seed'], color=spec['color'], stage=spec['stage'], result=result,
        score=score, reason=replay['reason'], failure=replay.get('failedSide'),
        plies=len(replay['frames'])-1, seconds=time.monotonic()-started, strengthEvidence=False)
    save(out/'summary.json', summary)
    checked = dict(passed=False, errors=[], summary=summary)
    try:
        checked.update(check(replay, rows, spec))
    except (AssertionError, KeyError, ValueError, TypeError) as exc:
        checked['errors'].append(repr(exc))
    save(out/'audit.json', checked)
    assert checked['passed'], 'Wire failure preserved: '+repr(checked['errors'])
    return checked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.index is not None:
        save(args.output/'result.json', wire(plan, plan['games'][args.index], args.output))
        return
    with locked_job(args.plan) as job:
        assert read(ROOT/plan['prerequisite'])['passed']
        assert read(ROOT/plan['completionReview'])['passed']
        assert read(ROOT/plan['completionReview'])['targetGatePassed']
        assert len(plan['games']) == 8
        assert all(sum(s['stage'] == stage and s['color'] == color for s in plan['games']) == 2
                   for stage in ('short', 'normal') for color in ('white', 'black'))
        results = []
        for i, spec in enumerate(plan['games']):
            label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--index', i, '--output', job.out/label], spec['wallSeconds'])
            result = read(folder/'result.json')
            results.append(result)
            job.record(completedGames=len(results), safetyPoints=sum(r['summary']['score'] for r in results),
                       failures=sum(bool(r['summary']['failure']) for r in results))
        normal = [r for r in results if r['summary']['stage'] == 'normal']
        passes = (all(r['reorderedTransferDecisions'] > 0 for r in normal)
                  and not any(r['nonemptyEmergencies'][0] for r in results))
        save(job.out/'gate.json', dict(passed=passes, integrityPassed=True, games=results,
            completedGames=8, protocolSha256=sha(args.plan), sourcePins=len(plan['hashes']),
            newGames=8, strengthEvidence=False, linuxValidated=False, defaultChanged=False,
            next='Independent raw-game review and a separately preregistered24game parent comparison require a passing gate. No automatic strength run or promotion.'))


if __name__ == '__main__':
    main()
