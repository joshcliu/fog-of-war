"""Read-only closed audit of streaming history/rollout diagnostics."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys
import time
import traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import read,save,sha
from benchmarks.history_particles.review import audit,truth_audit


def review(path):
    plan=read(path);out=ROOT/plan['output'];rows=read(out/'results.json')
    pins={p:sha(ROOT/p) for p in plan['hashes']}
    assert pins==plan['hashes']==read(out/'inputs-before.json')==read(out/'inputs-after.json')
    assert read(out/'contracts.json')['passed'] and read(out/'terminal.json')['completed']
    assert not (out/'failure.json').exists()
    assert sha(ROOT/'dist/fogitos-selected-2026-11-13.zip')==plan['releaseSha256']
    assert len(rows)==len(plan['jobs'])==24
    counts={name:dict(queries=0,complete=0,exhausted=0,running=0,lateComplete=0,searchAtLeast32=0,
        actualPlacement=0,retainedHistories=0,distinctEndpoints=0) for name in ('stream','cold')}
    colors=Counter();histories=0;queries=0;seeds=set();late=[]
    for result,job in zip(rows,plan['jobs']):
        assert job['id']==result['id'] and job['seed'] not in seeds;seeds.add(job['seed'])
        private=read(ROOT/job['private']);raw=read(ROOT/job['truth']);side=private['side'];colors[side]+=1
        assert sha(ROOT/job['private'])==job['privateSha256'] and sha(ROOT/job['truth'])==job['truthSha256']
        n=job['queries'][-1]
        expected=dict(side=side,observations=[f[side] for f in raw['frames'][:n+1]],
            ownMoves={str(f['ply']):f['move'] for f in raw['frames'][1:n+1] if (f['ply']%2==1)==(side=='white')},liveEndpoint=True)
        assert private==expected
        work=read(ROOT/job['output']/'work.json')
        assert len(work)==25 and result['totalUpdates']==25
        assert abs(sum(w['seconds'] for w in work)-result['totalUpdateSeconds'])<1e-9
        assert all(w['seconds']<=job['beliefSeconds']+.5 for w in work)
        assert [q['ply'] for q in result['queries']]==job['queries']
        for query in result['queries']:
            folder=ROOT/job['output']/f"ply-{query['ply']:03d}"
            given=read(folder/'query.json');saved=read(folder/'summary.json')
            assert given['observations']==private['observations'][:query['ply']+1]
            assert given['ownMoves']=={k:v for k,v in private['ownMoves'].items() if int(k)<=query['ply']}
            for name in ('stream','cold'):
                run=query['runs'][name];original=saved['runs'][name]
                assert original=={k:v for k,v in run.items() if k!='truth'}
                export=read(folder/(name+'-histories.json'));search=read(folder/(name+'-search.json'))
                report=audit(given,export);truth=truth_audit(given,export,raw)
                assert report==run['audit'] and truth==run['truth'] and search==run['search']
                assert export['state']==run['state'] and export['completedPlies']==run['completed']
                assert run['beliefSeconds']<=job['beliefSeconds']+.5 and search['seconds']<=job['searchSeconds']+.5
                if search['available']:
                    assert export['state']=='complete' and search['rootCount']==job['particles']
                    snapshot=search['snapshot'];rounds=snapshot['rounds']
                    assert search['rounds']==rounds==sum(snapshot['worldCounts'])
                    if rounds:
                        values={a:snapshot['sums'][i]/rounds for i,a in enumerate(search['actions'])}
                        assert values==snapshot['values']
                        assert snapshot['chosen']==max(search['actions'],key=lambda a:values[a])
                    else: assert snapshot['values'] is None and snapshot['chosen'] is None
                else: assert export['state']!='complete' and search['rounds']==0
                count=counts[name];count['queries']+=1;count[run['state']]+=1
                count['lateComplete']+=query['ply']>=48 and run['state']=='complete'
                count['searchAtLeast32']+=search['rounds']>=32
                count['actualPlacement']+=truth['actualPlacementPresent']
                count['retainedHistories']+=report['histories'];count['distinctEndpoints']+=report['distinctEndpoints']
                histories+=report['histories']
            queries+=1
            if query['ply']>=48:
                late.append(dict(id=job['id'],game=raw['id'],side=side,
                    stream=query['runs']['stream']['state'],cold=query['runs']['cold']['state'],
                    streamDepth=query['runs']['stream']['completed'],rounds=query['runs']['stream']['search']['rounds']))
    assert colors=={'white':12,'black':12} and queries==72
    checks=dict(lateCompleteAtLeast12=counts['stream']['lateComplete']>=12,
        completeGainAtLeast12=counts['stream']['complete']>=counts['cold']['complete']+12,
        atLeast32RoundsOn90PercentComplete=counts['stream']['searchAtLeast32']>=.9*counts['stream']['complete'],
        actualPlacementNoRegression=counts['stream']['actualPlacement']>=counts['cold']['actualPlacement'])
    gate=read(out/'gate.json');assert counts==gate['counts'] and checks==gate['checks'] and all(checks.values())==gate['diagnosticGate']
    artifacts={str(p.relative_to(ROOT)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()}
    return dict(passed=True,sourcePins=len(pins),sourceHashes=pins,artifactHashes=artifacts,
        cases=24,queries=queries,replayedHistories=histories,counts=counts,checks=checks,
        diagnosticGate=all(checks.values()),lateExamples=late,playingGames=0,strengthQualified=False,
        protocolSha256=sha(path),reviewerSha256=sha(Path(__file__)))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False);started=time.monotonic()
    try:
        with (ROOT/'results/.source-slot.lock').open('a+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with compute_slot('closed-streaming-rollouts-review'):result=review(a.plan)
        result.update(seconds=time.monotonic()-started,finishedAt=datetime.now(timezone.utc).isoformat())
        save(a.output/'review.json',result)
        print(json.dumps({k:v for k,v in result.items() if k not in ('sourceHashes','artifactHashes','lateExamples')},indent=2))
    except BaseException:
        (a.output/'failure.txt').write_text(traceback.format_exc());raise


if __name__=='__main__':main()
