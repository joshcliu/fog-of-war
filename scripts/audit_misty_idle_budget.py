"""Read-only audit of every closed attempt in an idle-budget study fetch.

This never starts a bot. A live prefix is not a completed strength evaluation.
The report snapshots the fetched ledger and hashes immutable closed evidence.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_v1_opponents.match import audit_protocol
from benchmarks.misty_idle_budget.match import audit_idle
from scripts.audit_misty_opponent_cohort import audit_admission


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    assert not args.report.exists()
    plan = read(args.plan)
    out = ROOT/plan['output']
    progress = read(out/'progress.json')
    manifest = read(ROOT/plan['manifest'])
    remote = Path(manifest['source'].split('/.build/')[0])
    assert read(out/'protocol.json') == plan
    assert read(out/'frozen-candidate.json')['protocolSha256'] == sha(args.plan)
    expected = []
    names = list(plan['opponents'])
    for stage in plan['stageOrder']:
        for pair in range(plan[stage]['gamesPerOpponent']//2):
            for name in names[pair % len(names):]+names[:pair % len(names)]:
                seed = plan['opponents'][name][stage+'SeedStart']+pair
                expected.extend((stage,name,seed,color) for color in ('black','white'))
    keys = [(a['stage'],a['opponent'],a['seed'],a['color']) for a in progress['attempts']]
    assert keys == expected[:len(keys)] and len(keys) == len(set(keys))
    records, files = [], [args.plan, Path(__file__)]
    for attempt,key in zip(progress['attempts'],keys):
        stage,name,seed,color = key
        folder = out/'matches'/f'{stage}-{name}-{seed}-{color}'
        if attempt['status'] == 'running':
            assert key == keys[-1]  # Preserve the pending attempt, without scoring it.
            continue
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0, attempt
        spec = plan[stage]
        execution = read(folder/'execution.json')
        assert execution['returncode'] == 0 and not execution.get('error')
        assert execution['peakProcessTreeRssBytes'] < plan['resources']['aggregateRssGateGiB']*1024**3
        game_dir = folder/'game'
        game = read(game_dir/'summary.json')['games'][0]
        assert (game['opponent'],game['seed'],game['color']) == (name,seed,color)
        replay = read(game_dir/game['replay'])
        assert not game['failure'] and not replay.get('failedSide')
        assert game['result'] == replay['result'] and game['reason'] == replay['reason']
        assert game['plies'] == len(replay['frames'])-1 <= spec['maxPlies']
        assert replay['result'] in ('1-0','0-1','1/2-1/2')
        score = .5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if color=='white' else '0-1'))
        assert game['score'] == score
        remote_game = remote/plan['output']/'matches'/folder.name/'game'
        launch = read(folder/'command.json')
        assert launch['cpuLane'] == plan['resources']['cpuAffinity']
        assert launch['command'] == [manifest['python'],str(remote/'benchmarks/misty_thp/launch.py'),
            '--mode','off','--',manifest['python'],str(remote/'benchmarks/misty_idle_budget/match.py'),
            '--plan',str(remote/args.plan.relative_to(ROOT)),'--opponent',name,'--stage',stage,
            '--seed',str(seed),'--color',color,'--output',str(remote_game)]
        sides = [color,'black' if color=='white' else 'white']
        rows, commands, kinds = {}, [], {}
        for i,(bot_name,side,suffix) in enumerate(zip(['candidate',name],sides,['-metrics.jsonl','-opponent-metrics.jsonl'])):
            bot = plan['bots'][bot_name]
            metrics = remote_game/f'{seed}-{color}{suffix}'
            cmd = ([manifest['python'],str(remote/bot['adapter'])] if bot['kind']=='bounded-misty'
                   else [str(remote/bot['binary'])]) + bot['flags'] + ['--seed',str(seed+i*1000000)]
            if bot['kind']=='bounded-misty': cmd += ['--stockfish',manifest['stockfish']]
            commands.append(cmd+['--metrics',str(metrics)])
            rows[side] = [json.loads(line) for line in (game_dir/metrics.name).read_text().splitlines()]
            kinds[side] = bot['kind']
        assert read(game_dir/'commands.json') == (commands if color=='white' else commands[::-1])
        assert rows[color] == game['metrics']
        startup = audit_protocol(replay,rows,kinds,spec)
        audit = read(game_dir/'audit.json')
        assert audit['passed'] and not any(audit.get(k) for k in ('candidateForfeits','opponentForfeits','clockAnomalies','protocolErrors'))
        activations = recoveries = 0
        mechanisms = []
        for row in rows[color]:
            activated,recovered = audit_idle(row)
            activations += activated; recoveries += recovered
            if activated or row['source']=='emergency':
                mechanisms.append({k:row[k] for k in ('ply','move','source','currentWorlds','enumerationComplete',
                    'budgetSeconds','beliefSeconds','decisionSeconds','idleBeliefBudget')})
        emergencies = sum(r['source']=='emergency' for r in rows[color])
        assert (activations,recoveries,emergencies) == (audit['idleBudgetActivations'],audit['idleBudgetRecoveries'],audit['candidateEmergencyDecisions'])
        opponent_emergencies = sum(r['source']=='emergency' for r in rows[sides[1]]) if name=='parent' else None
        opponent_fallbacks = sum(bool(r.get('fallback',False)) for r in rows[sides[1]]) if name=='incumbent' else None
        assert (opponent_emergencies,opponent_fallbacks) == (audit['opponentEmergencyDecisions'],audit['opponentFallbackDecisions'])
        admission_path = out/'host-admission'/f'{folder.name}.jsonl'
        admission = audit_admission(admission_path,plan,256)
        records.append(dict(stage=stage,opponent=name,seed=seed,color=color,score=score,plies=game['plies'],
            startup=startup,decisions=len(rows[color]),emergencies=emergencies,activations=activations,
            recoveries=recoveries,mechanisms=mechanisms,admissionSeconds=admission))
        files.extend(p for p in folder.rglob('*') if p.is_file());files.append(admission_path)
    assert records, 'No closed attempts to audit'
    report = dict(passed=True,createdAt=datetime.now(timezone.utc).isoformat(),
        scope='All closed attempts in the fetched ordered prefix; exact commands, private wire, both clocks, telemetry, admission and memory.',
        fetchedProgress=progress,records=records,closedGames=len(records),
        strengthGames=sum(r['stage']=='screen' for r in records),
        strengthConclusion=False,defaultChanged=False,
        inputHashes={str(p.resolve().relative_to(ROOT)):sha(p) for p in files},
        limitations=['Not an authoritative process-status check or final all-attempt cohort audit.',
                    'Safety outcomes do not measure normal-clock strength. Frozen binaries remain verified by the locked remote runner.'])
    args.report.parent.mkdir(parents=True,exist_ok=True)
    with args.report.open('x') as stream:
        json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps(dict(passed=True,closedGames=len(records),strengthGames=report['strengthGames'],
        emergencies=sum(r['emergencies'] for r in records),activations=sum(r['activations'] for r in records),
        recoveries=sum(r['recoveries'] for r in records))))


if __name__ == '__main__': main()
