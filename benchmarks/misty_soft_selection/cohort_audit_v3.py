"""Read-only audit of the completed soft-selection V3 cohort; never launches bot compute.

Recomputes the user's 20/24 goal from individual replays, commands and clocks.
It does not infer general strength or authorize a default promotion.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_soft_selection.guard_contract import audit_row
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.host_admission import assess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--remote-status', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    require(not args.report.exists(), 'Refuse to overwrite an audit')
    report = dict(createdAt=datetime.now(timezone.utc).isoformat(), passed=False,
                  goalAchieved=False, promotion=False, games=[], inputHashes={})

    def read(path):
        report['inputHashes'][str(path)] = digest(path)
        return json.loads(path.read_text())

    try:
        plan = read(args.plan)
        require(plan['status'] == 'registered', 'Unregistered plan')
        require(plan['goalPoints'] == 20 and plan['screen']['games'] == 24, 'Goal changed')
        status = read(args.remote_status)
        worker = [j for j in status['jobs'] if j['id'] == plan['id']]
        require(len(worker) == 1, 'Missing/ambiguous worker')
        worker = worker[0]
        require(worker['status'] == 'completed' and worker['exitCode'] == 0
                and worker['processPresent'] is False, 'Worker not verified terminal')
        report['remoteVerifiedAt'] = status['checkedAt']
        require(worker['host'] == plan['resources']['host'], 'Wrong compute host')
        require(datetime.fromisoformat(plan['registeredAt']) < datetime.fromisoformat(worker['startedAt'])
                < datetime.fromisoformat(worker['completedAt']), 'Registration/job chronology mismatch')
        require(worker['cpuAffinity'] == plan['resources']['cpuAffinity'], 'Affinity changed')
        require(worker['addressSpaceLimitGiB'] == 8, 'Memory limit changed')
        out = ROOT / plan['output']
        progress = read(out / 'progress.json')
        require(progress['status'] == 'complete; no promotion', 'Incomplete cohort')
        require(len(progress['attempts']) == 32, 'Missing or extra attempts')
        require(all(a['status'] == 'completed' and a['returncode'] == 0
                    for a in progress['attempts']), 'Failed attempt')
        frozen = read(out / 'frozen-candidate.json')
        hardware = read(out / 'hardware.json')
        require(hardware['lanes'][0] == plan['resources']['cpuAffinity'], 'Wrong timed lane')
        require(frozen['protocolSha256'] == digest(args.plan), 'Protocol identity mismatch')
        require(frozen['candidateFiles'] == plan['expectedFilesSha256'], 'Changed source lock')
        require(frozen['flags'] == plan['flags'], 'Changed flags')
        require(frozen['profileDelta'] == {'gadget_opening_plies': [14, 0]}, 'Changed profile delta')
        require(frozen['royalPriority'] is False and frozen['softNeighborhood'] is True
                and frozen['treeRefinement'] is True and frozen['nativeRebuilt'] is False,
                'Unexpected implementation combination')
        manifest = frozen['manifest']
        parent_path = ROOT / plan['baselineManifest']
        require(digest(parent_path) == frozen['manifestSha256'], 'Changed runtime manifest')
        require(read(parent_path) == manifest, 'Runtime manifest contents differ')
        remote_root = Path(manifest['source'].split('/.build/')[0])

        local_checked, remote_only = [], []
        for name, expected in {**manifest['expectedFilesSha256'], **plan['expectedFilesSha256']}.items():
            path = ROOT / name
            if path.exists():
                require(digest(path) == expected, 'Locked file changed: ' + name)
                local_checked.append(name)
            else:
                # Excluded Linux runtime assets cannot be rehashed on the Mac.
                # The frozen runner verifies them remotely before every game
                # and again before its terminal completion state.
                require(name.startswith('.build/') or name.startswith('results/sketch5-2026-10-25/incumbent/reference/assets/'),
                        'Missing non-runtime evidence: ' + name)
                remote_only.append(name)
        report['locallyRehashedFiles'] = local_checked
        report['remoteRuntimeChecks'] = dict(files=remote_only,
            basis='Frozen runner verified files before every game and before successful terminal completion; binaries excluded from local fetch.')

        # Prospectively changed admission policy: global pressure remains gated;
        # idle fractions are recorded only. Actual referee startup is audited per game.
        spec=plan['hostAdmission']
        require(spec['minimumPinnedIdleFraction']==0.0, 'Unexpected admission policy')
        labels=['initial']+[f'{stage}-{seed}-{color}' for stage in ('safety','screen')
            for seed in range(plan[stage]['seedPairs'][0],plan[stage]['seedPairs'][1]+1)
            for color in ('black','white')]
        require({p.stem for p in (out/'host-admission').glob('*.jsonl')}==set(labels), 'Host gate ledger mismatch')
        waited=0.
        for label in labels:
            path=out/'host-admission'/(label+'.jsonl')
            report['inputHashes'][str(path)]=digest(path)
            rows=[json.loads(line) for line in path.read_text().splitlines()];consecutive=0
            for i,r in enumerate(rows):
                before,after=dict(r['before']),dict(r['after'])
                for sample in (before,after):sample['ticks']={int(k):v for k,v in sample['ticks'].items()}
                result=assess(before,after,plan['resources']['cpuAffinity'],256,spec)
                require(result['eligible']==r['eligible'] and result['checks']==r['checks'], 'Host assessment mismatch')
                seconds=(datetime.fromisoformat(after['at'])-datetime.fromisoformat(before['at'])).total_seconds()
                require(seconds>=spec['sampleSeconds']-.1,'Too-short host sample')
                consecutive=consecutive+1 if result['eligible'] else 0
                require(consecutive==r['consecutive'],'Broken consecutive sample count')
                require(consecutive<spec['consecutiveSamples'] or i==len(rows)-1,'Continued after admitted')
            require(consecutive==spec['consecutiveSamples'],'Host gate did not pass')
            require(rows[-1]['elapsedSeconds']<=spec['maximumWaitPerGateSeconds']+1,'Wait bound exceeded')
            waited+=rows[-1]['elapsedSeconds']
        require(waited<=spec['maximumTotalWaitSeconds']+1,'Total wait bound exceeded')
        require(plan['initializationPolicy']['refereeSeconds'] == 15
                and plan['initializationPolicy']['extraStartupProbes'] is False,
                'Unexpected initialization policy')
        require(not (out / 'startup-preflight.json').exists(), 'Unregistered warmup/probe')
        report['hostAdmission'] = dict(passed=True, gates=len(labels), totalWaitSeconds=waited)
        report['actualGameInitializations'] = []
        init_checks = read(out / 'initialization-contract-checks.json')
        require(init_checks == dict(passed=True, validReplays=4,
            rejectedCases=['missing_ready', 'late_ready', 'early_move', 'early_observation', 'changed_clock'],
            engineWork=False), 'Initialization contract validation failed')
        computed = {}
        for stage in ('safety', 'screen'):
            spec = plan[stage]
            require((spec['base'], spec['increment']) == ((180, 2) if stage == 'screen' else (30, .5)),
                    'Clock specification changed')
            summary = read(out / (stage + '-summary.json'))
            games = summary['games']
            expected_keys = {(seed, color) for seed in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1)
                             for color in ('black', 'white')}
            actual_keys = [(g['seed'], g['color']) for g in games]
            require(len(games) == spec['games'] == len(expected_keys), 'Incomplete stage')
            require(len(set(actual_keys)) == len(actual_keys) and set(actual_keys) == expected_keys,
                    'Wrong seeds, duplicate game or color imbalance')
            attempts = [(a['seed'], a['color']) for a in progress['attempts'] if a['stage'] == stage]
            require(attempts == actual_keys, 'Attempt ledger mismatch')
            points = 0.
            for g in games:
                seed, color = g['seed'], g['color']
                folder = out / f'matches/{stage}-{seed}-{color}'
                game_dir = folder / 'game'
                execution = read(folder / 'execution.json')
                require(execution['returncode'] == 0 and not execution.get('error'), 'Failed execution')
                commands = read(game_dir / 'commands.json')
                candidate = [manifest['python'], str(remote_root / 'benchmarks/misty_soft_selection/adapter.py'),
                    *plan['flags'], '--source', manifest['source'], '--seed', str(seed), '--stockfish', manifest['stockfish'],
                    '--metrics', str(remote_root / plan['output'] / f'matches/{stage}-{seed}-{color}/game/{seed}-{color}-metrics.jsonl')]
                opponent = [str(remote_root / 'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
                    '--mode', 'research', '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
                    '--retained-worlds', '4096', '--recovery-checkpoints', '0', '--seed', str(seed + 1000000),
                    '--metrics', str(remote_root / plan['output'] / f'matches/{stage}-{seed}-{color}/game/{seed}-{color}-opponent-metrics.jsonl')]
                require(commands == ([candidate, opponent] if color == 'white' else [opponent, candidate]),
                        'Candidate or frozen opponent command changed')
                replay_path = out / g['replay']
                require(replay_path.resolve().parent == game_dir.resolve(), 'Replay outside expected game')
                replay = read(replay_path)
                require(replay['result'] in ('1-0', '0-1', '1/2-1/2') and not replay.get('failedSide'), 'Forfeit/unfinished game')
                require(not g['failure'] and not replay.get('warnings'), 'Failure or replay warning')
                require(not replay['protocol'].get('truncated'), 'Truncated wire evidence')
                require(replay['result'] == g['result'] and replay['reason'] == g['reason'], 'Summary/result mismatch')
                require(replay['timeControl'] == {'baseSeconds': spec['base'], 'incrementSeconds': spec['increment']},
                        'Replay clock differs from registered clock')
                initialization = audit_startup(replay)
                require(initialization == g['initializationAudit'], 'Initialization audit mismatch')
                report['actualGameInitializations'].append(dict(stage=stage, seed=seed, color=color, **initialization))
                score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if color == 'white' else '0-1'))
                require(score == g['score'], 'Incorrect score')
                points += score
                frames = replay['frames']
                require([f['ply'] for f in frames] == list(range(len(frames))), 'Broken frame order')
                require(len(frames) - 1 == g['plies'], 'Ply count mismatch')
                require(frames[0]['clocks'] == [spec['base'], spec['base']], 'Wrong initial clocks')
                metrics_path = game_dir / f'{seed}-{color}-metrics.jsonl'
                metrics = [json.loads(line) for line in metrics_path.read_text().splitlines()]
                report['inputHashes'][str(metrics_path)] = digest(metrics_path)
                require(metrics == g['metrics'], 'Aggregate metrics differ from original log')
                expected_plies = list(range(0 if color == 'white' else 1, len(frames) - 1, 2))
                require([r['ply'] for r in metrics] == expected_plies, 'Missing/duplicate decision records')
                other_path = game_dir / f'{seed}-{color}-opponent-metrics.jsonl'
                other_metrics = [json.loads(line) for line in other_path.read_text().splitlines()]
                report['inputHashes'][str(other_path)] = digest(other_path)
                other_plies = list(range(1 if color == 'white' else 0, len(frames) - 1, 2))
                require(len(other_metrics) == len(other_plies), 'Missing opponent telemetry')
                for ply, row in zip(other_plies, other_metrics):
                    actor = ply % 2
                    before, after = frames[ply], frames[ply + 1]
                    charged = before['clocks'][actor] + spec['increment'] - after['clocks'][actor]
                    require(row['move'] == after['move'], 'Opponent replay/metric mismatch')
                    require(abs(row['clockAtPrompt'] - before['clocks'][actor]) < 2e-6, 'Opponent input clock mismatch')
                    require(row['decisionSeconds'] <= charged + .002, 'Uncharged opponent decision work')
                for ply in range(len(frames) - 1):
                    before, after = frames[ply], frames[ply + 1]
                    actor = ply % 2
                    require(abs(before['clocks'][1 - actor] - after['clocks'][1 - actor]) <= 1e-6,
                            'Opponent clock changed off-turn')
                    charged = before['clocks'][actor] + spec['increment'] - after['clocks'][actor]
                    require(charged >= -2e-6 and min(after['clocks']) > 0, 'Invalid charged clock')
                for row in metrics:
                    audit_row(row)
                    require(row.get('softNeighborhood') is True, 'Soft-selection flag absent')
                    before, after = frames[row['ply']], frames[row['ply'] + 1]
                    actor = row['ply'] % 2
                    charged = before['clocks'][actor] + spec['increment'] - after['clocks'][actor]
                    require(row['move'] == after['move'], 'Published move differs from telemetry')
                    require(abs(row['inputClockSeconds'] - before['clocks'][actor]) < 2e-6, 'Wrong input clock')
                    clock = row['inputClockSeconds']
                    budget = min(max(0., clock - min(.25, .10 * clock)),
                                 min(5., .8 * spec['increment'] + max(0., clock - 10.) / 50.))
                    require(abs(budget - row['budgetSeconds']) < 1e-9, 'Changed turn budget')
                    require(row['decisionSeconds'] <= budget + .1, 'Internal overrun')
                    require(row['decisionSeconds'] <= charged + .002, 'Uncharged decision work')
                    require(row['virtualBytes'] < 6 * 1024**3 and row['treeNodes'] <= 8192, 'Resource gate violation')
                for event in replay['protocol']['events']:
                    if event['direction'] != 'input':
                        continue
                    text = event['text']
                    if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
                        require(text == frames[event['ply']][event['side']], 'Wrong private observation')
                    else:
                        require(text in ('fow', f"w {spec['base']} {spec['increment']}", f"b {spec['base']} {spec['increment']}")
                                or _is_clock(text), 'Unexpected non-private input')
                audit = read(game_dir / 'audit.json')
                for key in ('candidateForfeits', 'opponentForfeits', 'clockAnomalies',
                            'overshoots', 'memoryViolations', 'missingMetrics', 'guardContractFailures'):
                    require(key in audit and not audit[key], 'Failed audit: ' + key)
                report['games'].append(dict(stage=stage, seed=seed, color=color, score=score,
                    plies=g['plies'], decisions=len(metrics), emergencyDecisions=sum(r['source'] == 'emergency' for r in metrics),
                    replay=str(replay_path), passed=True))
            require(points == summary['results']['points'] == progress['stages'][stage]['points'], 'Stage points mismatch')
            require(not summary['results']['partial'] and summary['results']['cleanAudits'], 'Stage incomplete/dirty')
            computed[stage] = dict(games=len(games), points=points,
                                   wins=sum(g['score'] == 1 for g in games),
                                   draws=sum(g['score'] == .5 for g in games),
                                   losses=sum(g['score'] == 0 for g in games))
        report.update(passed=True, scores=computed,
                      goalAchieved=computed['screen']['points'] >= 20)
        require(report['goalAchieved'] == progress['goalAchieved'], 'Goal flag disagrees with evidence')
    except Exception as error:
        report.update(error=repr(error), passed=False, goalAchieved=False)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as target:
        json.dump(report, target, indent=2)
        target.write('\n')
    print(json.dumps({k: v for k, v in report.items()
                      if k in ('passed', 'goalAchieved', 'scores', 'error')}))
    if not report['passed']:
        raise SystemExit(1)


def _is_clock(text):
    import math
    try:
        return math.isfinite(float(text)) and float(text) > 0
    except ValueError:
        return False


if __name__ == '__main__':
    main()
