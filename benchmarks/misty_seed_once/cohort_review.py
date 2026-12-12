"""Audit closed repair games and private diagnostics without executing a bot.

A closed prefix can describe behavior but cannot select a candidate. Terminal
selection additionally requires the complete 64-game ledger and a fresh snapshot
showing that the exact remote worker completed and is no longer present.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_early_guard.cohort_review import admission
from benchmarks.misty_idle_budget.match import audit_idle
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_seed_once.validation import candidate_spec, diagnostic_labels, select_completed, source_schedule
from benchmarks.misty_time_allocation.mechanism_review import describe
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_validation.audit import audit_game
from benchmarks.misty_validation.contracts import command_for


def read(path):
    return json.loads(Path(path).read_text())


def require_terminal(snapshot, progress, job_id, protocol):
    jobs = [job for job in snapshot['jobs'] if job['id'] == job_id]
    assert len(jobs) == 1
    job = jobs[0]
    assert job['status'] == 'completed' and job['exitCode'] == 0
    assert job['processPresent'] is False and job['pid'] > 0
    command = job['command']
    assert command.count('--plan') == 1 and command[command.index('--plan')+1] == protocol
    assert 'benchmarks/misty_seed_once/study.py' in command
    assert datetime.fromisoformat(snapshot['checkedAt']) >= datetime.fromisoformat(progress['checkedAt'])
    assert progress['status'] == 'completed; no automatic promotion or confirmation'
    assert progress['active'] is None and progress['pending'] is None
    return job


def diagnostics(source, root, remote):
    gate = read(root/'preflight-gate.json')
    assert all(gate[k] for k in ('passed', 'defaultOffParity', 'nativeAndPartitionContracts', 'cliAndWireContracts'))
    assert not gate['strengthEvidence']
    assert read(root/'cli-contract/result.json')['passed']
    wire = read(root/'startup-wire/result.json')
    assert wire['passed'] and len(wire['cases']) == 8 and not wire['strengthEvidence']
    base = read(root/'native-parent/result.json')
    assert base['passed']
    for arm in source['arms']:
        assert read(root/f'native-{arm}-off/result.json')['cases'] == base['cases']
        native = read(root/f'contracts-{arm}/result.json')
        assert native['passed'] and len(native['cases']) == 8
        assert all(case['allStatsPreserved'] and case['newLeafValuesUpdated'] for case in native['cases'])
        assert all(native[k] for k in ('resetAndCarryover', 'emptyAndInvalid', 'explicitStatePreserved'))
        manifest = read(root/(arm+'-manifest.json'))
        assert manifest['defaultEnabled'] is False
        assert all(gate['hashes'][name] == digest for name, digest in manifest['hashes'].items())
        for key in ('native', 'solver'):
            relative = str(Path(native['identity'][key]).relative_to(remote))
            assert manifest['hashes'][relative] == native['identity'][key+'Sha256']
    oracle = read(root/'reach-oracle/result.json')
    assert oracle['passed'] and len(oracle['cases']) == 36 and oracle['passes'] == 216
    assert oracle['transactionalRejections'] == 6
    assert all(case['passes'] == 6 and case['maxError'] < 1e-9 for case in oracle['cases'])
    partition = read(root/'private-partition/result.json')
    assert partition['passed'] and partition['hiddenTruthNotUsed'] and len(partition['cases']) == 14
    reconstructed = []
    for index, path in enumerate(source['cases']):
        feature = read(ROOT/path)
        assert feature['privateInputsOnly']
        parent = read(root/f'private-{index}-parent/result.json')
        for arm in source['arms']:
            off = read(root/f'private-{index}-{arm}-off/result.json')
            assert off['passed'] and off['fingerprint'] == parent['fingerprint']
            folder = root/f'private-{index}-{arm}-on'
            result, row, events = (read(folder/name) for name in ('result.json', 'decision.json', 'events.json'))
            assert result['passed'] and result['privateInputsOnly'] and result['enabled']
            assert result['visitedStateChanges'] == sum(e['visited'] and e['changed'] for e in events) == 0
            assert result['visitedSeedCalls'] == sum(e['visited'] for e in events)
            assert row['source'] == 'search' and not row['error'] and not row['searchInterrupted']
            assert row['iterations'] == source['privateIterations'] and not row['guardIncomplete']
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['currentWorlds'] == len(feature['roots']) and set(row['roots']) == set(feature['roots'])
            audit_decision(row, feature['observations'][-1], feature['color'])
            audit_idle(row)
            reconstructed.append(dict(case=index, arm=arm, oldResets=parent['visitedStateChanges'],
                preservedCalls=result['visitedSeedCalls'], newResets=result['visitedStateChanges']))
    assert reconstructed == gate['development'] and any(case['oldResets'] for case in reconstructed)
    return dict(passed=True, development=reconstructed, defaultOffParity=True, oraclePasses=216,
                partitionCases=14, newGames=0)


def review(plan):
    source = read(ROOT/plan['cohortProtocol'])
    root = ROOT/source['output']
    assert read(root/'protocol.json') == source
    progress = read(ROOT/plan['progressSnapshot'])
    names = diagnostic_labels(source)
    scheduled = source_schedule(source)
    labels = names+[f'{arm}-{phase}-{seed}-{color}' for arm, phase, seed, color in scheduled]
    attempts = progress['attempts']
    assert [a['id'] for a in attempts] == labels[:len(attempts)]
    closed = [a for a in attempts if a['status'] == 'completed']
    assert closed == attempts[:len(closed)] and len(attempts)-len(closed) <= 1
    assert all(a['status'] == 'running' for a in attempts[len(closed):])
    count = len(closed)-len(names)
    assert 0 <= count == plan['closedGames'] <= 64
    assert all(a['returncode'] == 0 for a in closed)
    manifest = read(ROOT/source['manifest'])
    remote = Path(manifest['source']).parents[2]
    available, unavailable = [], []
    for name, digest in source['expectedFilesSha256'].items():
        path = ROOT/name
        if path.exists():
            assert sha(path) == digest, name
            available.append(name)
        else:
            unavailable.append(name)
    native = diagnostics(source, root, remote)
    waits = []
    for entry in closed:
        folder = root/entry['id']
        execution = read(folder/'execution.json')
        assert all(entry[key] == value for key, value in execution.items())
        assert execution['returncode'] == 0
        assert execution['peakProcessTreeRssBytes'] < source['resources']['aggregateRssGateGiB']*1024**3
        assert read(folder/'command.json')['cpuLane'] == source['resources']['cpuAffinity']
        waits.append(admission(root/'host-admission'/(entry['id']+'.jsonl'), source, plan['logicalCPUs']))
    groups, reports, records = {}, [], {}
    for entry, (arm, phase, seed, color) in zip(closed[len(names):], scheduled):
        folder = root/entry['id']
        data = folder/'game'
        stage = 'smoke' if phase == 'safety-short' else 'screen'
        clock = source[stage]
        game = read(data/'summary.json')['games'][0]
        recorded = read(data/'audit.json')
        assert (game['seed'], game['color'], game['opponent']) == (seed, color, 'parent')
        assert recorded['passed'] and not game['failure']
        assert not any(recorded[k] for k in ('candidateForfeits', 'opponentForfeits', 'clockAnomalies', 'protocolErrors'))
        assert entry['elapsedSeconds'] <= clock['maxGameSeconds']+5
        replay = read(data/game['replay'])
        assert (replay['result'], replay['reason'], len(replay['frames'])-1) == (game['result'], game['reason'], game['plies'])
        assert game['result'] in ('1-0', '0-1', '1/2-1/2') and game['plies'] <= clock['maxPlies']
        score = .5 if game['result'] == '1/2-1/2' else float(game['result'] == ('1-0' if color == 'white' else '0-1'))
        assert game['score'] == score
        sides = [color, 'white' if color == 'black' else 'black']
        paths = [data/f'{seed}-{color}{suffix}' for suffix in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
        rows = {side: [json.loads(line) for line in path.read_text().splitlines()] for side, path in zip(sides, paths)}
        assert game['metrics'] == rows[color]
        specs = [candidate_spec(source, arm, remote, plan['cohortProtocol']), source['parent']]
        commands = [command_for(remote, spec, manifest, seed+i*1000000, remote/path.relative_to(ROOT))
                    for i, (spec, path) in enumerate(zip(specs, paths))]
        assert read(data/'commands.json') == (commands if color == 'white' else commands[::-1])
        child = dict(source, opponents=['parent'], bots=dict(zip(('candidate', 'parent'), specs)))
        child_path = root/(arm+'-matches.json')
        assert read(child_path) == child
        outer = read(folder/'command.json')['command']
        assert outer == [manifest['python'], str(remote/'benchmarks/misty_thp/launch.py'), '--mode', 'off', '--',
            manifest['python'], str(remote/'benchmarks/misty_seed_once/match.py'), '--plan', str(remote/child_path.relative_to(ROOT)),
            '--opponent', 'parent', '--stage', stage, '--seed', str(seed), '--color', color,
            '--output', str(remote/data.relative_to(ROOT))]
        checked = audit_game(replay, rows, dict(zip(sides, specs)), clock)
        for side, field in zip(sides, ('candidateEmergencyDecisions', 'opponentEmergencyDecisions')):
            assert recorded[field] == checked['sides'][side]['emergencyDecisions']
        key = arm+'-'+phase
        records.setdefault(key, []).append({k: v for k, v in game.items() if k != 'metrics'})
        for role, side in zip(('candidate', 'parent'), sides):
            groups.setdefault(key+':'+role, []).extend(rows[side])
        reports.append(dict(arm=arm, phase=phase, seed=seed, color=color, score=score,
            reason=game['reason'], plies=game['plies'], candidate=describe(rows[color]), parent=describe(rows[sides[1]])))
    for key, recorded in progress['stages'].items():
        games = records.get(key, [])
        tally = dict(games=len(games), points=sum(g['score'] for g in games), wins=sum(g['score'] == 1 for g in games),
            draws=sum(g['score'] == .5 for g in games), losses=sum(g['score'] == 0 for g in games), failures=0)
        assert all(recorded[k] == value for k, value in tally.items())
        assert recorded['expectedGames'] == (24 if key.endswith('-screen') else 4)
        assert recorded['partial'] == (len(games) != recorded['expectedGames'])
    selected, terminal = None, False
    if plan['requireTerminal']:
        assert progress == read(root/'progress.json') and count == 64
        require_terminal(read(ROOT/plan['remoteStatus']), progress, source['id'], plan['cohortProtocol'])
        for group, entries in records.items():
            assert entries == read(root/(group+'-games.json'))
        selected = select_completed(source, progress, records)
        terminal = True
        assert sum(waits) <= source['hostAdmission']['maximumTotalWaitSeconds']
    return dict(passed=True, terminalVerified=terminal, selectedArm=selected, games=count, failures=0,
        diagnosticProcesses=len(names), diagnostics=native, sourceProtocolSha256=sha(ROOT/plan['cohortProtocol']),
        progressSha256=sha(ROOT/plan['progressSnapshot']), admissionSeconds=sum(waits),
        localSourcePinsVerified=len(available), unavailableSourcePins=unavailable,
        groups={key: describe(rows) for key, rows in groups.items()}, gamesReviewed=reports,
        newGames=0, goalComplete=False, confirmationPassed=False, defaultChanged=False,
        limitations='Descriptive repair-cohort evidence. A prefix cannot select a candidate. '
        'Unavailable Linux artifacts are covered by the worker checks, not rehashed on this Mac. '
        'No normal-clock result is inferred from short-clock safety games.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    plan = read(args.plan)
    if args.check:
        result = review(plan)
        save(ROOT/plan['output']/'audit.json', result)
        print(json.dumps({k: result[k] for k in ('passed', 'games', 'terminalVerified', 'selectedArm')}))
        return
    with locked_job(args.plan) as job:
        job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--check'], plan['wallSeconds']-10)


if __name__ == '__main__':
    main()
