"""Read-only, closed-game allocation analysis; no counterfactual strength claims."""
import argparse
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_time_allocation.audit import audit
from benchmarks.misty_early_guard.cohort_review import admission, schedule


def read(path): return json.loads(Path(path).read_text())


def recovery_window(allowance):
    # Deadline measured from turn start, before the ordinary belief phase.
    # Positive does NOT mean this much extra recovery time remains afterward.
    return max(0., allowance-min(.15, .10*allowance)-1.)


def classify(row):
    idle = row['idleBeliefBudget']
    eligible = idle['initialWorlds'] == 0 and not idle['initialComplete']
    return dict(
        initialUnfinishedEmpty=eligible,
        continuationImpossibleAtTurnStart=eligible and recovery_window(row['budgetSeconds']) == 0.,
        continuationActivated=idle['extraSlices'] > 0,
        continuationRecovered=idle['recovered'],
        finalUnfinishedEmpty=row['currentWorlds'] == 0 and not row['enumerationComplete'],
        finalCompletedEmpty=row['currentWorlds'] == 0 and row['enumerationComplete'],
        emergency=row['source'] == 'emergency',
        optionalGuardIncomplete=bool(row['guardIncomplete']))


def describe(rows):
    counts = {k: sum(classify(r)[k] for r in rows) for k in classify(rows[0])} if rows else {}
    return dict(decisions=len(rows), **counts,
        decisionSeconds=sum(r['decisionSeconds'] for r in rows),
        beliefSeconds=sum(r['beliefSeconds'] for r in rows),
        extraBeliefSeconds=sum(r['idleBeliefBudget']['extraSeconds'] for r in rows),
        allowanceSeconds=sum(r['budgetSeconds'] for r in rows),
        medianDecisionSeconds=statistics.median(r['decisionSeconds'] for r in rows) if rows else None,
        medianClockSeconds=statistics.median(r['inputClockSeconds'] for r in rows) if rows else None)


def review(plan):
    assert recovery_window(.5) == recovery_window(1.) == 0.
    assert abs(recovery_window(2.)-.85) < 1e-12
    cohort=read(ROOT/plan['cohortProtocol']); root=ROOT/cohort['output']
    progress=read(ROOT/plan['progressSnapshot']); frozen=read(root/'frozen-candidates.json')
    assert read(root/'protocol.json') == cohort
    assert frozen['protocolSha256'] == sha(ROOT/plan['cohortProtocol'])
    assert frozen['candidateFiles'] == cohort['expectedFilesSha256']
    for name,digest in frozen['candidateFiles'].items(): assert sha(ROOT/name) == digest, name
    expected=schedule(cohort); attempts=progress['attempts']
    keys=[tuple(a[k] for k in ('stage','arm','seed','color')) for a in attempts]
    assert keys == expected[:len(keys)] and len(set(keys)) == len(keys)
    closed=[a for a in attempts if a['status']=='completed']
    assert len(closed)==plan['closedGames'] and attempts[:len(closed)] == closed
    assert len(attempts)-len(closed)<=1 and all(a['status']=='running' for a in attempts[len(closed):])
    manifest=read(ROOT/cohort['manifest']); remote_root=Path(manifest['source']).parents[2]
    reports=[]; groups={}
    for entry in closed:
        stage,arm,seed,color=(entry[k] for k in ('stage','arm','seed','color'))
        label=f'{stage}-{arm}-{seed}-{color}'; folder=root/'matches'/label; data=folder/'game'
        stem=f'{seed}-{color}'; game=read(data/'summary.json')['games'][0]
        execution=read(folder/'execution.json'); recorded=read(data/'audit.json')
        assert entry['returncode']==execution['returncode']==0
        assert entry['peakProcessTreeRssBytes']==execution['peakProcessTreeRssBytes']<6*1024**3
        assert execution['elapsedSeconds']<=cohort[stage]['maxGameSeconds']+5
        assert (game['arm'],game['seed'],game['color'])==(arm,seed,color)
        assert recorded['passed'] and not game['failure']
        replay=read(data/(stem+'.json')); sides=[color,'white' if color=='black' else 'black']
        paths=[data/(stem+s) for s in ('-metrics.jsonl','-opponent-metrics.jsonl')]
        rows={s:[json.loads(line) for line in p.read_text().splitlines()] for s,p in zip(sides,paths)}
        assert game['metrics']==rows[color]
        assert (replay['result'],replay['reason'],len(replay['frames'])-1)==(game['result'],game['reason'],game['plies'])
        assert game['plies']<=cohort[stage]['maxPlies']
        expected_score=.5 if game['result']=='1/2-1/2' else float(game['result']==('1-0' if color=='white' else '0-1'))
        assert game['score']==expected_score
        commands=[[manifest['python'],str(remote_root/cohort['bots'][bot]['adapter']),*cohort['bots'][bot]['flags'],
            '--seed',str(seed+i*1000000),'--stockfish',manifest['stockfish'],'--metrics',str(remote_root/path.relative_to(ROOT))]
            for i,(bot,path) in enumerate(zip((arm,'parent'),paths))]
        assert read(data/'commands.json')==(commands if color=='white' else commands[::-1])
        outer=read(folder/'command.json'); assert outer['cpuLane']==cohort['resources']['cpuAffinity']
        assert outer['command']==[manifest['python'],str(remote_root/'benchmarks/misty_thp/launch.py'),'--mode','off','--',
            manifest['python'],str(remote_root/'benchmarks/misty_time_allocation/match.py'),'--plan',str(remote_root/plan['cohortProtocol']),
            '--arm',arm,'--stage',stage,'--seed',str(seed),'--color',color,'--output',str(remote_root/data.relative_to(ROOT))]
        checked=audit(replay,rows,dict(zip(sides,[arm,None])),cohort[stage])
        assert checked==recorded['detail']
        admission(root/'host-admission'/(label+'.jsonl'),cohort,256)
        for role,side in zip(('candidate','parent'),sides):
            for row in rows[side]:
                c=classify(row)
                if c['continuationImpossibleAtTurnStart']: assert not c['continuationActivated']
            groups.setdefault(stage+':'+arm+':'+role,[]).extend(rows[side])
        emergencies=[r for r in rows[color] if r['source']=='emergency']
        last=rows[color][-1] if rows[color] else None
        final=None
        if last:
            kg=last['kingGuard'] or {}; counts=kg.get('counts',{})
            final=dict(ply=last['ply'],move=last['move'],source=last['source'],clock=last['inputClockSeconds'],
                currentWorlds=last['currentWorlds'],enumerationComplete=last['enumerationComplete'],
                riskWorlds=kg.get('worlds'),selectedRisk=counts.get(last['move']),
                zeroSampledRiskAlternatives=[m for m,v in counts.items() if v[0]>0 and v[1]==0 and m!=last['move']],
                privateObservation=replay['frames'][last['ply']][color])
        reports.append(dict(stage=stage,arm=arm,seed=seed,color=color,score=game['score'],reason=game['reason'],plies=game['plies'],
            candidate=describe(rows[color]),parent=describe(rows[sides[1]]),lastCandidateDecision=final,
            emergencies=[dict(ply=r['ply'],clock=r['inputClockSeconds'],budget=r['budgetSeconds'],beliefSeconds=r['beliefSeconds'],
                decisionSeconds=r['decisionSeconds'],recoveryWindowFromStart=recovery_window(r['budgetSeconds']),
                **classify(r)) for r in emergencies]))
    return dict(passed=True,games=len(closed),decisions=sum(len(v) for v in groups.values()),
        sourcePins=len(frozen['candidateFiles']),groups={k:describe(v) for k,v in groups.items()},gamesReviewed=reports,
        limitations='Descriptive closed prefix, not causal estimates. Different arms play different histories. '
        'Positive recovery window is a turn-start deadline, not guaranteed extra work. '
        'Capped safety scores are not strength scores. No private input is reconstructed from referee truth.',
        newGames=0,strengthEvidence=False,selectionAuthorized=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--check',action='store_true')
    a=p.parse_args();plan=read(a.plan)
    if a.check:
        result=review(plan);save(ROOT/plan['output']/'audit.json',result)
        print(json.dumps({k:result[k] for k in ('passed','games','decisions')}));return
    with locked_job(a.plan) as job:
        job.run('review',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--check'],plan['wallSeconds']-10)


if __name__=='__main__':main()
