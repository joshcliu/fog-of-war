"""Read-only replay/attempt audit of the THP confirmation's admission stop."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.host_admission import assess
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_soft_selection.guard_contract import audit_row


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--status', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    assert not args.report.exists()
    report = dict(passed=False, studyComplete=False, confirmationPassed=False, games=[], stages={}, gates=[],
                  createdAt=datetime.now(timezone.utc).isoformat(), auditorSha256=sha(Path(__file__)), inputHashes={})

    def read(p):
        report['inputHashes'][str(p)] = sha(p)
        return json.loads(p.read_text())

    try:
        plan = read(args.plan)
        out = ROOT / plan['output']
        progress = read(out / 'progress.json')
        frozen = read(out / 'frozen-candidate.json')
        parent_plan = read(ROOT / plan['parentProtocol'])
        status = read(args.status)
        job = next(j for j in status['jobs'] if j['id'] == plan['id'])
        assert job['status'] == 'failed' and job['processPresent'] is False
        assert job['cpuAffinity'] == plan['resources']['cpuAffinity'] and job['addressSpaceLimitGiB'] == 8
        assert progress['status'] == 'stopped; review required' and progress['activeGame'] is None
        assert 'HostNotReady' in progress['error'] and 'no next game launched' in progress['error']
        assert frozen['protocolSha256'] == sha(args.plan)
        assert frozen['candidateFiles'] == parent_plan['expectedFilesSha256']
        assert frozen['flags'] == plan['flags'] == parent_plan['flags']
        assert frozen['manifestSha256'] == sha(ROOT / plan['baselineManifest'])
        manifest = frozen['manifest']
        local = remote_only = 0
        for name, expected in {**manifest['expectedFilesSha256'], **plan['expectedFilesSha256']}.items():
            p = ROOT / name
            if p.exists():
                assert sha(p) == expected, name
                local += 1
            else:
                assert name.startswith(('.build/', 'results/sketch5-2026-10-25/incumbent/reference/assets/')), name
                remote_only += 1
        remote = Path(manifest['source'].split('/.build/')[0])
        attempted = []
        for stage in ('safety', 'confirmation'):
            spec = plan[stage]
            summary = read(out / (stage + '-summary.json'))
            games = summary['games']
            declared = [(s, c) for s in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1) for c in ('black', 'white')]
            actual = [(g['seed'], g['color']) for g in games]
            assert actual == declared[:len(actual)]
            attempts = [a for a in progress['attempts'] if a['stage'] == stage]
            assert [(a['seed'], a['color']) for a in attempts] == actual
            assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in attempts)
            points = decisions = emergencies = 0
            for game in games:
                seed, color = game['seed'], game['color']
                label = f'{stage}-{seed}-{color}'
                attempted.append(label)
                folder = out / 'matches' / label
                gd = folder / 'game'
                replay = read(out / game['replay'])
                frames = replay['frames']
                assert not game['failure'] and not replay.get('failedSide') and not replay.get('warnings')
                assert replay['result'] in ('1-0', '0-1', '1/2-1/2') and replay['result'] == game['result']
                assert replay['reason'] == game['reason'] and len(frames) - 1 == game['plies']
                assert [f['ply'] for f in frames] == list(range(len(frames)))
                assert replay['timeControl'] == dict(baseSeconds=spec['base'], incrementSeconds=spec['increment'])
                audit_startup(replay)
                score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if color == 'white' else '0-1'))
                assert score == game['score']
                points += score
                execution = read(folder / 'execution.json')
                assert execution['returncode'] == 0 and not execution.get('error')
                launch = read(folder / 'command.json')
                assert launch['cpuLane'] == plan['resources']['cpuAffinity']
                expected_launch = [manifest['python'], str(remote / 'benchmarks/misty_thp/launch.py'), '--mode', 'off', '--',
                    manifest['python'], str(remote / 'benchmarks/misty_resolve_throughout/match.py'),
                    '--manifest', str(remote / plan['baselineManifest']), '--seed', str(seed), '--color', color,
                    '--base', str(spec['base']), '--increment', str(spec['increment']),
                    '--max-plies', str(spec['maxPlies']), '--output', str(remote / plan['output'] / 'matches' / label / 'game')]
                assert launch['command'] == expected_launch
                cm = remote / plan['output'] / 'matches' / label / 'game' / f'{seed}-{color}-metrics.jsonl'
                om = cm.with_name(f'{seed}-{color}-opponent-metrics.jsonl')
                candidate = [manifest['python'], str(remote / 'benchmarks/misty_resolve_throughout/adapter.py'), *plan['flags'],
                             '--seed', str(seed), '--stockfish', manifest['stockfish'], '--metrics', str(cm)]
                opponent = [str(remote / 'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'), '--mode', 'research',
                    '--seconds', '1', '--worlds', '256', '--capacity', '1000000', '--retained-worlds', '4096',
                    '--recovery-checkpoints', '0', '--seed', str(seed + 1000000), '--metrics', str(om)]
                assert read(gd / 'commands.json') == ([candidate, opponent] if color == 'white' else [opponent, candidate])
                wire = {}
                for event in replay['protocol']['events']:
                    if event['direction'] != 'input':
                        continue
                    text = event['text']
                    if len(text) == 64 and not set(text) - set('?-PNBRQKpnbrqk'):
                        assert text == frames[event['ply']][event['side']]
                    else:
                        try:
                            clock = float(text)
                        except ValueError:
                            assert text in ('fow', f"w {spec['base']} {spec['increment']}", f"b {spec['base']} {spec['increment']}")
                            continue
                        key = event['side'], event['ply']
                        assert key not in wire
                        wire[key] = clock
                for ply, (before, after) in enumerate(zip(frames, frames[1:])):
                    actor = ply % 2
                    assert min(after['clocks']) > 0
                    assert abs(before['clocks'][1 - actor] - after['clocks'][1 - actor]) < 1e-6
                    assert before['clocks'][actor] + spec['increment'] - after['clocks'][actor] >= -2e-6
                for ours in (True, False):
                    side = color if ours else ('black' if color == 'white' else 'white')
                    path = gd / (cm.name if ours else om.name)
                    report['inputHashes'][str(path)] = sha(path)
                    rows = [json.loads(line) for line in path.read_text().splitlines()]
                    plies = list(range(0 if side == 'white' else 1, len(frames) - 1, 2))
                    assert len(rows) == len(plies)
                    if ours:
                        assert rows == game['metrics'] and [r['ply'] for r in rows] == plies
                    for ply, row in zip(plies, rows):
                        clock = wire[side, ply]
                        before, after = frames[ply], frames[ply + 1]
                        charged = before['clocks'][ply % 2] + spec['increment'] - after['clocks'][ply % 2]
                        assert row['move'] == after['move'] and row['decisionSeconds'] <= charged + .002
                        assert abs(row['inputClockSeconds' if ours else 'clockAtPrompt'] - clock) < 2e-6
                        if ours:
                            budget = min(max(0., clock - min(.25, .1 * clock)),
                                         min(5., .8 * spec['increment'] + max(0., clock - 10.) / 50.))
                            assert abs(row['budgetSeconds'] - budget) < 1e-9
                            assert row['decisionSeconds'] <= budget + .1
                            assert row['virtualBytes'] < 6 * 1024**3 and row['treeNodes'] <= 8192
                            audit_row(row)
                            decisions += 1
                            emergencies += row['source'] == 'emergency'
                audit = read(gd / 'audit.json')
                for key in ('candidateForfeits', 'opponentForfeits', 'clockAnomalies', 'overshoots', 'memoryViolations', 'missingMetrics'):
                    assert key in audit and not audit[key]
                report['games'].append(dict(stage=stage, seed=seed, color=color, points=score, plies=game['plies']))
            assert points == summary['results']['points'] == progress['stages'][stage]['points']
            report['stages'][stage] = dict(games=len(games), points=points, decisions=decisions, emergencies=emergencies, failures=0)
        assert len(attempted) == len(progress['attempts']) == 19
        pending = progress['pendingGame']
        pending_label = f"{pending['stage']}-{pending['seed']}-{pending['color']}"
        assert not (out / 'matches' / pending_label).exists()
        for path in sorted((out / 'host-admission').glob('*.jsonl')):
            report['inputHashes'][str(path)] = sha(path)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            consecutive = 0
            failures = {}
            for row in rows:
                before, after = dict(row['before']), dict(row['after'])
                for sample in (before, after):
                    sample['ticks'] = {int(k): v for k, v in sample['ticks'].items()}
                actual = assess(before, after, plan['resources']['cpuAffinity'], 256, plan['hostAdmission'])
                for key in ('eligible', 'checks', 'load1', 'cpuPressure', 'memoryPressure'):
                    assert actual[key] == row[key]
                assert actual['idleByCpu'] == {int(k): v for k, v in row['idleByCpu'].items()}
                assert (datetime.fromisoformat(after['at']) - datetime.fromisoformat(before['at'])).total_seconds() >= 19.9
                consecutive = consecutive + 1 if actual['eligible'] else 0
                assert consecutive == row['consecutive']
                for key, ok in actual['checks'].items():
                    if not ok:
                        failures[key] = failures.get(key, 0) + 1
            report['gates'].append(dict(label=path.stem, samples=len(rows), passed=consecutive == 3,
                failedChecks=failures, seconds=rows[-1]['elapsedSeconds']))
        assert {g['label'] for g in report['gates']} == set(attempted + [pending_label])
        assert [g['label'] for g in report['gates'] if not g['passed']] == [pending_label]
        report.update(passed=True, totalGameAttempts=19, failedGameAttempts=0, failedAdmissionGates=1,
            pendingUnattemptedGame=pending, terminalReason=progress['error'], locallyRehashedFiles=local,
            remoteOnlyRuntimeFiles=remote_only,
            remoteHashEvidence='Frozen runner verified artifacts before each game and before entering the final admission gate; no post-stop rehash claimed.')
    except BaseException as error:
        report['error'] = repr(error)
        raise
    finally:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('games', 'gates', 'inputHashes')}, indent=2))


if __name__ == '__main__':
    main()
