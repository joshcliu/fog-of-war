"""Read-only audit of the complete, terminal 20-game opponent study.

No engine execution or changed selection rule. Preserve any failed audit.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.audit_misty_opponent_snapshot import read, sha, audit_protocol
from benchmarks.host_admission import assess


def audit_game(folder, plan, manifest, stage, source_plan):
    remote = Path(manifest['source'].split('/.build/')[0])
    spec = plan[stage]
    game_dir = folder / 'game'
    game = read(game_dir / 'summary.json')['games'][0]
    opponent, seed, color = game['opponent'], game['seed'], game['color']
    assert opponent in plan['opponents']
    count = spec['gamesPerOpponent'] // 2
    start = plan['opponents'][opponent][stage+'SeedStart']
    assert start <= seed < start+count and color in ('black', 'white')
    assert folder.name == f'{stage}-{opponent}-{seed}-{color}'
    replay = read(game_dir / game['replay'])
    assert not replay.get('failedSide') and not game['failure']
    assert game['result'] == replay['result'] and game['reason'] == replay['reason']
    assert game['plies'] == len(replay['frames'])-1 <= spec['maxPlies']
    expected_score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if color == 'white' else '0-1'))
    assert replay['result'] in ('1/2-1/2','1-0','0-1') and game['score'] == expected_score
    execution = read(folder / 'execution.json')
    assert execution['returncode'] == 0 and not execution.get('error')
    remote_game = remote / plan['output'] / 'matches' / folder.name / 'game'
    launch = read(folder / 'command.json')
    assert launch['cpuLane'] == plan['resources']['cpuAffinity']
    assert launch['command'] == [manifest['python'], str(remote / 'benchmarks/misty_thp/launch.py'),
        '--mode', 'off', '--', manifest['python'], str(remote / 'benchmarks/misty_v1_opponents/match.py'),
        '--plan', str(remote / source_plan), '--opponent', opponent, '--stage', stage,
        '--seed', str(seed), '--color', color, '--output', str(remote_game)]
    ids = ['candidate', opponent]
    paths = [remote_game / f'{seed}-{color}{suffix}' for suffix in ('-metrics.jsonl','-opponent-metrics.jsonl')]
    commands = []
    for i, (name, metrics) in enumerate(zip(ids, paths)):
        bot = plan['bots'][name]
        prefix = ([manifest['python'], str(remote / bot['adapter'])] if bot['kind'] == 'bounded-misty'
                  else [str(remote / bot['binary'])])
        cmd = prefix + bot['flags'] + ['--seed', str(seed+i*1000000)]
        if bot['kind'] == 'bounded-misty':
            cmd += ['--stockfish', manifest['stockfish']]
        commands.append(cmd + ['--metrics', str(metrics)])
    assert read(game_dir / 'commands.json') == (commands if color == 'white' else commands[::-1])
    sides = [color, 'white' if color == 'black' else 'black']
    rows = {s:[json.loads(line) for line in (game_dir / p.name).read_text().splitlines()]
            for s,p in zip(sides, paths)}
    assert rows[color] == game['metrics']
    kinds = {s:plan['bots'][n]['kind'] for s,n in zip(sides, ids)}
    startup = audit_protocol(replay, rows, kinds, spec)
    audit = read(game_dir / 'audit.json')
    assert audit['passed'] and not any(audit.get(k) for k in ('candidateForfeits','opponentForfeits','clockAnomalies','protocolErrors'))
    candidate_emergencies = sum(r['source']=='emergency' for r in rows[color])
    opponent_emergencies = (sum(r['source']=='emergency' for r in rows[sides[1]])
                            if kinds[sides[1]]=='bounded-misty' else None)
    opponent_fallbacks = (sum(bool(r.get('fallback', False)) for r in rows[sides[1]])
                          if kinds[sides[1]]=='native-auxiliary' else None)
    assert audit['candidateEmergencyDecisions'] == candidate_emergencies
    assert audit['opponentEmergencyDecisions'] == opponent_emergencies
    assert audit['opponentFallbackDecisions'] == opponent_fallbacks
    return dict(opponent=opponent, seed=seed, color=color, plies=game['plies'], initialization=startup,
        candidateDecisions=len(rows[color]), opponentDecisions=len(rows[sides[1]]),
        candidateEmergencyDecisions=candidate_emergencies,
        opponentEmergencyDecisions=opponent_emergencies,
        opponentFallbackDecisions=opponent_fallbacks,
        candidateBookMoves=sum(r['source']=='book' for r in rows[color]))


def schedule(plan, stage):
    names = list(plan['opponents'])
    result = []
    for pair in range(plan[stage]['gamesPerOpponent']//2):
        ordered = names[pair % len(names):] + names[:pair % len(names)]
        for name in ordered:
            seed = plan['opponents'][name][stage+'SeedStart'] + pair
            result.extend((stage, name, seed, color) for color in ('black','white'))
    return result


def audit_admission(path, plan, logical_cpus):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows
    consecutive = 0
    spec = plan['hostAdmission']
    for i, row in enumerate(rows):
        before, after = dict(row['before']), dict(row['after'])
        for sample in (before, after):
            sample['ticks'] = {int(k):v for k,v in sample['ticks'].items()}
        recalculated = assess(before, after, plan['resources']['cpuAffinity'], logical_cpus, spec)
        for key in ('eligible','checks','load1','cpuPressure','memoryPressure'):
            assert row[key] == recalculated[key]
        assert recalculated['idleByCpu'] == {int(k):v for k,v in row['idleByCpu'].items()}
        seconds = (datetime.fromisoformat(after['at'])-datetime.fromisoformat(before['at'])).total_seconds()
        assert seconds >= spec['sampleSeconds']-.1
        if i:
            assert rows[i-1]['after'] == row['before']
        consecutive = consecutive+1 if recalculated['eligible'] else 0
        assert consecutive == row['consecutive']
        assert consecutive < spec['consecutiveSamples'] or i == len(rows)-1
    assert consecutive == spec['consecutiveSamples']
    assert rows[-1]['elapsedSeconds'] <= spec['maximumWaitPerGateSeconds']+1
    return rows[-1]['elapsedSeconds']


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--status', type=Path, required=True, help='Direct remote terminal status snapshot')
    p.add_argument('--resources', type=Path, required=True, help='Read-only Sketch5 resource inventory')
    p.add_argument('--report', type=Path, required=True)
    args = p.parse_args()
    assert not args.report.exists()
    plan_path = ROOT/'benchmarks/plans/sketch5-misty-v1-opponents-2026-11-03-v1.json'
    plan = read(plan_path)
    out = ROOT/plan['output']
    report = dict(passed=False, confirmationPassed=False, defaultChanged=False, uploaded=False)
    try:
        status = read(args.status)
        job = next(j for j in status['jobs'] if j['id'] == plan['id'])
        assert job['status'] == 'completed' and job['exitCode'] == 0 and not job['processPresent']
        assert read(ROOT/'results/remote-jobs'/plan['id']/'state.json')['exitCode'] == 0
        assert read(out/'protocol.json') == plan
        provenance = read(out/'provenance.json')
        assert provenance['protocolSha256'] == sha(plan_path)
        assert provenance['manifestSha256'] == plan['manifestSha256'] == sha(ROOT/plan['manifest'])
        assert provenance['candidateSha256'] == sha(ROOT/plan['frozenCandidate'])
        assert provenance['auxiliaryLockSha256'] == sha(ROOT/plan['auxiliaryLock'])
        assert provenance['auxiliaryFrozenFiles'] == plan['auxiliaryFrozenFiles']
        assert read(out/'preflight.json')['passed'] is True
        # Local policy and wire-audit inputs must still match the locked protocol.
        for name, digest in plan['expectedFilesSha256'].items():
            assert sha(ROOT/name) == digest, name
        manifest = read(ROOT/plan['manifest'])
        resources = read(args.resources)
        assert resources['host'] == plan['resources']['host'] and resources['logicalCPUs'] == 256
        progress = read(out/'progress.json')
        assert progress['status'] == 'complete; review before packaging or upload'
        assert progress['activeGame'] is None and progress['pendingGame'] is None
        expected = schedule(plan,'smoke') + schedule(plan,'screen')
        assert len(expected) == 44 and len(set(expected)) == 44
        attempts = progress['attempts']
        assert [(a['stage'],a['opponent'],a['seed'],a['color']) for a in attempts] == expected
        assert all(a['status']=='completed' and a['returncode']==0 for a in attempts)
        labels = ['-'.join(map(str,e)) for e in expected]
        assert {p.name for p in (out/'matches').iterdir()} == set(labels)
        assert {p.stem for p in (out/'host-admission').glob('*.jsonl')} == set(labels)
        records, totals, waited = [], {}, 0.
        for stage in ('smoke','screen'):
            summary = read(out/(stage+'-summary.json'))
            assert set(summary['games']) == set(summary['audits']) == set(summary['results']) == set(plan['opponents'])
            for name in plan['opponents']:
                entries = [e for e in expected if e[:2] == (stage,name)]
                raw_games, audits, group = [], [], []
                for entry in entries:
                    folder = out/'matches'/'-'.join(map(str,entry))
                    result = audit_game(folder,plan,manifest,stage,str(plan_path.relative_to(ROOT)))
                    result['stage'] = stage
                    raw = read(folder/'game/summary.json')['games'][0]
                    raw['replay'] = str((folder/'game'/raw['replay']).relative_to(out))
                    raw_games.append(raw)
                    audits.append(read(folder/'game/audit.json'))
                    group.append(result)
                    waited += audit_admission(out/'host-admission'/(folder.name+'.jsonl'),plan,resources['logicalCPUs'])
                assert raw_games == summary['games'][name] and audits == summary['audits'][name]
                points = sum(g['score'] for g in raw_games)
                expected_count = plan[stage]['gamesPerOpponent']
                assert len(group) == expected_count and {g['color'] for g in group} == {'black','white'}
                tally = dict(games=len(group),points=points,wins=sum(g['score']==1 for g in raw_games),
                    draws=sum(g['score']==.5 for g in raw_games),losses=sum(g['score']==0 for g in raw_games),
                    failures=0,partial=False,cleanAudits=True,
                    candidateEmergencyDecisions=sum(g['candidateEmergencyDecisions'] for g in group),
                    favorableForProvisionalV1=stage=='screen' and points>=12)
                for key,value in tally.items():
                    assert summary['results'][name][key] == value, (stage,name,key)
                    assert progress['stages'][stage+':'+name][key] == value, (stage,name,key)
                records.extend(group)
                totals[stage+':'+name] = dict(tally,
                    opponentEmergencyDecisions=(sum(g['opponentEmergencyDecisions'] for g in group)
                        if plan['bots'][name]['kind']=='bounded-misty' else None),
                    opponentFallbackDecisions=(sum(g['opponentFallbackDecisions'] for g in group)
                        if plan['bots'][name]['kind']=='native-auxiliary' else None))
        assert waited <= plan['hostAdmission']['maximumTotalWaitSeconds']+1
        assert abs(waited-progress['admissionSecondsCharged']) < .5
        favorable = all(totals['screen:'+n]['favorableForProvisionalV1'] for n in plan['opponents'])
        assert progress['favorableForProvisionalV1'] == favorable
        files = [p for p in out.rglob('*') if p.is_file()]
        files.extend([args.status,args.resources,plan_path,Path(__file__),
                      ROOT/'scripts/audit_misty_opponent_snapshot.py',
                      ROOT/'benchmarks/misty_v1_opponents/match.py',
                      ROOT/'benchmarks/misty_v1_opponents/decision_contract.py'])
        report.update(passed=True, gamesAudited=len(records), smokeGames=4, strengthGames=40,
            records=records, totals=totals, hostAdmissionSeconds=waited,
            favorableForProvisionalV1=favorable,
            inputHashes={str(p.resolve().relative_to(ROOT)):sha(p) for p in files},
            limitations=['No deployment validation or formal 100-game confirmation.',
                        'Remote frozen runtime rehash is required before package export.',
                        'Whole game process-tree RSS is not an arena cgroup memory check.'])
    except Exception as error:
        report.update(error=repr(error), passed=False)
    report['createdAt'] = datetime.now(timezone.utc).isoformat()
    args.report.parent.mkdir(parents=True,exist_ok=True)
    with args.report.open('x') as stream:
        json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps({k:report[k] for k in ('passed','strengthGames','totals','error') if k in report},indent=2))
    if not report['passed']:raise SystemExit(1)


if __name__ == '__main__':
    main()
