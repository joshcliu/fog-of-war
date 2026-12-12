"""Read-only ledger, private-wire, command and host-admission review.

This never executes a bot. A closed prefix is not a terminal cohort, and a
terminal review additionally needs a fresh remote worker-absence snapshot.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.host_admission import assess
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_validation.audit import audit_game
from benchmarks.misty_validation.contracts import summarize


def read(path):
    return json.loads(Path(path).read_text())


def schedule(cohort):
    names = list(cohort['arms'])
    return [(stage, arm, cohort['arms'][arm][stage+'SeedStart']+pair, color)
            for stage in cohort['stageOrder']
            for pair in range(cohort[stage]['gamesPerArm']//2)
            for arm in names[pair % len(names):]+names[:pair % len(names)]
            for color in ('black', 'white')]


def admission(path, cohort, logical_cpus):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows
    consecutive, elapsed = 0, 0.
    for row in rows:
        samples = []
        for key in ('before', 'after'):
            sample = dict(row[key])
            sample['ticks'] = {int(k): v for k, v in sample['ticks'].items()}
            samples.append(sample)
        check = assess(*samples, cohort['resources']['cpuAffinity'], logical_cpus,
                       cohort['hostAdmission'])
        consecutive = consecutive+1 if check['eligible'] else 0
        assert row['consecutive'] == consecutive
        assert row['elapsedSeconds'] > elapsed
        elapsed = row['elapsedSeconds']
        for key in ('checks', 'eligible', 'load1', 'cpuPressure', 'memoryPressure'):
            assert row[key] == check[key], (path, key)
        assert {int(k): v for k, v in row['idleByCpu'].items()} == check['idleByCpu']
        dt = (datetime.fromisoformat(row['after']['at'])-
              datetime.fromisoformat(row['before']['at'])).total_seconds()
        assert dt >= cohort['hostAdmission']['sampleSeconds']-.1
    assert consecutive >= cohort['hostAdmission']['consecutiveSamples']
    return elapsed


def review(plan):
    cohort = read(ROOT/plan['cohortProtocol'])
    root = ROOT/cohort['output']
    progress = read(root/'progress.json')
    assert read(root/'protocol.json') == cohort
    frozen = read(root/'frozen-candidates.json')
    assert frozen['protocolSha256'] == sha(ROOT/plan['cohortProtocol'])
    assert frozen['candidateFiles'] == cohort['expectedFilesSha256']
    assert frozen['manifestSha256'] == sha(ROOT/cohort['manifest'])
    assert frozen['parentIdentitySha256'] == sha(ROOT/cohort['frozenParent'])
    manifest = read(ROOT/cohort['manifest'])
    remote_root = Path(manifest['source']).parents[2]
    expected = schedule(cohort)
    attempts = progress['attempts']
    keys = [(a['stage'], a['arm'], a['seed'], a['color']) for a in attempts]
    assert keys == expected[:len(keys)] and len(set(keys)) == len(keys)
    closed = [a for a in attempts if a['status'] == 'completed']
    assert len(closed) == plan['closedGames']
    assert attempts[:len(closed)] == closed
    assert all(a['status'] == 'running' for a in attempts[len(closed):])
    assert len(attempts)-len(closed) <= 1
    if plan['requireTerminal']:
        state = read(ROOT/plan['remoteStatus'])
        job = next(j for j in state['jobs'] if j['id'] == plan['job'])
        assert job['status'] == 'completed' and job['processPresent'] is False
        assert progress['status'].startswith('complete;') and len(closed) == len(expected) == 96
        assert progress['activeGame'] is None and progress['pendingGame'] is None
    reports, grouped, waits = [], {}, []
    waits.append(admission(root/'host-admission/composition-preflight.jsonl', cohort, plan['logicalCPUs']))
    for entry in closed:
        stage, arm, seed, color = (entry[k] for k in ('stage', 'arm', 'seed', 'color'))
        label = f'{stage}-{arm}-{seed}-{color}'
        folder = root/'matches'/label
        data = folder/'game'
        game = read(data/'summary.json')['games'][0]
        recorded = read(data/'audit.json')
        execution = read(folder/'execution.json')
        assert entry['returncode'] == execution['returncode'] == 0
        assert entry['peakRssBytes'] == execution['peakProcessTreeRssBytes'] < 6*1024**3
        assert execution['elapsedSeconds'] <= cohort[stage]['maxGameSeconds']+5
        assert (game['arm'], game['seed'], game['color']) == (arm, seed, color)
        assert recorded['passed'] and not game['failure']
        assert all(not recorded.get(k) for k in ('candidateForfeits', 'opponentForfeits',
                   'clockAnomalies', 'protocolErrors', 'missingMetrics', 'memoryViolations'))
        stem = f'{seed}-{color}'
        replay = read(data/game['replay'])
        assert (replay['result'], replay['reason'], len(replay['frames'])-1) == (
            game['result'], game['reason'], game['plies'])
        assert game['plies'] <= cohort[stage]['maxPlies']
        sides = [color, 'white' if color == 'black' else 'black']
        ids = [arm, 'parent']
        metric_paths = [data/(stem+s) for s in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
        rows = {s: [json.loads(v) for v in p.read_text().splitlines()]
                for s, p in zip(sides, metric_paths)}
        assert game['metrics'] == rows[color]
        commands = [[manifest['python'], str(remote_root/cohort['bots'][bot]['adapter']),
                     *cohort['bots'][bot]['flags'], '--seed', str(seed+i*1000000),
                     '--stockfish', manifest['stockfish'], '--metrics',
                     str(remote_root/path.relative_to(ROOT))]
                    for i, (bot, path) in enumerate(zip(ids, metric_paths))]
        assert read(data/'commands.json') == (commands if color == 'white' else commands[::-1])
        outer = read(folder/'command.json')
        assert outer['cpuLane'] == cohort['resources']['cpuAffinity']
        assert outer['command'] == [manifest['python'], str(remote_root/'benchmarks/misty_thp/launch.py'),
            '--mode', 'off', '--', manifest['python'], str(remote_root/'benchmarks/misty_early_guard/strength_match.py'),
            '--plan', str(remote_root/plan['cohortProtocol']), '--arm', arm, '--stage', stage,
            '--seed', str(seed), '--color', color, '--output', str(remote_root/data.relative_to(ROOT))]
        check = audit_game(replay, rows, dict(zip(sides, [cohort['bots'][i] for i in ids])), cohort[stage])
        for side, counter in zip(sides, ('candidateEmergencyDecisions', 'opponentEmergencyDecisions')):
            assert recorded[counter] == check['sides'][side]['emergencyDecisions']
        for counter in ('shieldOverrides', 'captorOverrides', 'idleBudgetActivations', 'idleBudgetRecoveries'):
            assert recorded[counter] == check['sides'][color][counter]
        waits.append(admission(root/'host-admission'/(label+'.jsonl'), cohort, plan['logicalCPUs']))
        key = stage+':'+arm
        group = grouped.setdefault(key, dict(games=[], audits=[], attempts=[]))
        group['games'].append(dict(game, opponent=arm))
        group['audits'].append(recorded)
        group['attempts'].append(entry)
        reports.append(dict(stage=stage, arm=arm, seed=seed, color=color, score=game['score'],
                            result=game['result'], plies=game['plies'], audit=check))
    totals = {}
    for key, group in grouped.items():
        stage, arm = key.split(':')
        slots = [(a, s, c) for t, a, s, c in expected if (t, a) == (stage, arm)]
        total = summarize(group['games'], group['audits'], group['attempts'], slots)
        recorded = progress['stages'][key]
        for field in ('games', 'points', 'wins', 'draws', 'losses', 'partial', 'cleanAudits'):
            assert total[field] == recorded[field], (key, field)
        totals[key] = total
    if plan['requireTerminal']:
        eligible = [a for a in cohort['selectionOrder'] if totals['screen:'+a]['points'] >= 15]
        selected = min(eligible, key=lambda a: (-totals['screen:'+a]['points'], cohort['selectionOrder'].index(a))) if eligible else None
        assert progress['selectedArm'] == selected
        assert sum(waits) <= cohort['hostAdmission']['maximumTotalWaitSeconds']
    return dict(passed=True, games=len(reports), decisions=sum(sum(s['decisions'] for s in r['audit']['sides'].values())
        for r in reports), terminalVerified=plan['requireTerminal'], totals=totals, reports=reports,
        provenance='Frozen manifest identity and all locally available pinned source hashes; remote-only binaries remain covered by the worker verification, not locally rehashed.',
        newGames=0, selectionAuthorized=False, goalComplete=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    plan = read(args.plan)
    if args.check:
        save(ROOT/plan['output']/'audit.json', review(plan))
        print(json.dumps(dict(passed=True, games=plan['closedGames']))); return
    with locked_job(args.plan) as job:
        job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--check'], plan['wallSeconds']-10)


if __name__ == '__main__':
    main()
