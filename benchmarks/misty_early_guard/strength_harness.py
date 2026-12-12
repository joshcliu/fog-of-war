"""Validate the entire three-arm schedule and both failure/selection contracts."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def checks(plan):
    from benchmarks.misty_early_guard.strength_study import schedule,summarize,select
    from benchmarks.misty_early_guard.strength_audit import audit_candidate
    schedules=[schedule(plan,s) for s in plan['stageOrder']]
    assert list(map(len,schedules))==[12,12,72]
    all_games=[g for stage in schedules for g in stage]
    assert len(all_games)==len(set(all_games))==96
    assert len({g[1] for g in all_games})==48
    for stage in plan['stageOrder']:
        for arm in plan['arms']:
            rows=[g for g in schedule(plan,stage) if g[0]==arm]
            assert len(rows)==plan[stage]['gamesPerArm']
            assert [r[2] for r in rows]==['black','white']*(len(rows)//2)
    audits=[dict(passed=True) for _ in range(24)];attempts=[dict(returncode=0) for _ in range(24)]
    for points in (14.5,15.,17.5,18.):
        scores=[1.]*int(points)+([.5] if points%1 else [])
        scores += [0.]*(24-len(scores))
        games=[dict(opponent='parent',seed=100+i//2,color=('black','white')[i%2],score=s,failure=None) for i,s in enumerate(scores)]
        total=summarize(games,audits,attempts,24)
        assert total['screenPassed']==(points>=15) and total['goalScoreReached']==(points>=18)
    rejected=[]
    for side in ('black','white'):
        bad=deepcopy(games);bad[0]['failure']=side
        assert not summarize(bad,audits,attempts,24)['screenPassed'];rejected.append('forfeit-'+side)
    assert not summarize(games[:-1],audits[:-1],attempts[:-1],24)['screenPassed']
    assert not summarize(games,audits,attempts+[dict(returncode=1)],24)['screenPassed']
    bad=deepcopy(audits);bad[0]['passed']=False
    assert not summarize(games,bad,attempts,24)['screenPassed']
    try:summarize(games+[games[0]],audits,attempts,24)
    except ValueError:rejected.append('duplicate')
    else:raise AssertionError('Duplicate accepted')
    totals={arm:deepcopy(total) for arm in plan['arms']}
    assert select(totals,plan['selectionOrder'])=='early'
    totals['shield']['points']=19.;assert select(totals,plan['selectionOrder'])=='shield'
    totals['captor']['partial']=True;assert select(totals,plan['selectionOrder']) is None
    row=json.loads((ROOT/plan['harnessDecision']).read_text())
    audit_candidate(row,None,plan['bots']['early']['flags'])
    for key,value in [('computedBeforeSearch',False),('completed',False),('endpoint',-1),('digest','bad'),('output','a1a1')]:
        bad=deepcopy(row);bad['kingGuard'][key]=value
        try:audit_candidate(bad,None,plan['bots']['early']['flags'])
        except AssertionError:rejected.append(key)
        else:raise AssertionError('Corrupt king table accepted')
    return dict(passed=True,scheduledGames=96,scheduledStrengthGames=72,balanced=True,
        allArmsRequiredBeforeSelection=True,rejectedCorruptions=rejected,strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--check',action='store_true')
    a=p.parse_args();spec=json.loads(a.plan.read_text());cohort=json.loads((ROOT/spec['cohortProtocol']).read_text())
    if a.check:print(json.dumps(checks(cohort)),flush=True);return
    with locked_job(a.plan) as job:
        folder=job.run('harness',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--check'],90)
        result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
        save(job.out/'gate.json',dict(passed=True,cohortSha256=sha(ROOT/spec['cohortProtocol']),checks=result,strengthEvidence=False))


if __name__=='__main__':main()
