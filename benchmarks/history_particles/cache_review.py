"""Audit closed cache comparisons; independently reconstruct the cost gate."""
import argparse
import statistics
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.cache_contracts import semantic
from benchmarks.history_particles.review import audit,truth_audit
from benchmarks.history_particles.study import read,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);began=time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            status=read(ROOT/plan['closedStatus']);protocol=read(ROOT/plan['studyProtocol'])
            assert status['state']['id']==protocol['id'] and status['processPresent'] is False
            assert status['state']['status']=='completed' and status['state']['exitCode']==0
            base=ROOT/protocol['output'];assert read(base/'terminal.json')['provenancePassed']
            assert read(base/'inputs-before.json')==read(base/'inputs-after.json')==protocol['hashes']
            assert {p:sha(ROOT/p) for p in protocol['hashes']}==protocol['hashes']
            rows=read(base/'results.json');byid={r['id']:r for r in rows}
            assert len(byid)==len(rows)==len(protocol['jobs'])==36
            count=0;by_ply={}
            for job in protocol['jobs']:
                folder=ROOT/job['folder'];private=read(folder/'query.json');export={}
                original=read(folder/'summary.json');truth_saved=read(folder/'truth-audit.json')
                replay=read(ROOT/protocol['truthReplays'][job['case']]);row=byid[job['id']]
                assert job['fixedSeed']==job['wallSeed']
                for mode in ('fixed','wall'):
                    for arm in ('baseline','cache'):
                        key=mode+'-'+arm;v=read(folder/(key+'.json'));export[key]=v
                        result=audit(private,v);truth=truth_audit(private,v,replay)
                        assert truth==truth_saved[key]
                        assert all(row['runs'][key][k]==val for k,val in {**original['runs'][key],**result,**truth}.items())
                        count+=result['histories']
                        if arm=='cache':
                            assert v['cache']['peakPositions']<=job['positionCapacity']
                            assert v['cache']['peakTransitions']<=job['transitionCapacity']
                assert semantic(export['fixed-baseline'])==semantic(export['fixed-cache'])
                for arm in ('baseline','cache'):
                    v=export['wall-'+arm];r=row['runs']['wall-'+arm]
                    if v['state'] in ('complete','exhausted'):
                        assert semantic(v)==semantic(export['fixed-'+arm])
                    assert r['seconds']<=job['seconds']+.5 and r['maxSliceSeconds']<=job['sliceSeconds']+.5
                    group=by_ply.setdefault(str(job['ply']),{}).setdefault(arm,dict(cases=0,complete=0,exhausted=0,incomplete=0,actualEndpoints=0))
                    group['cases']+=1;group['complete']+=v['state']=='complete';group['exhausted']+=v['state']=='exhausted';group['incomplete']+=v['state']=='running'
                    group['actualEndpoints']+=truth_saved['wall-'+arm]['actualEndpointPresent']
            median=statistics.median(r['runs']['fixed-baseline']['seconds']/r['runs']['fixed-cache']['seconds'] for r in rows)
            complete={arm:sum(r['runs']['wall-'+arm]['state']=='complete' for r in rows) for arm in ('baseline','cache')}
            passed=median>=1.5 and complete['cache']>=complete['baseline']+6
            gate=read(base/'gate.json')
            assert gate['mechanicsPassed'] and gate['medianFixedWorkSpeedup']==median
            assert gate['equalTimeComplete']==complete and gate['componentGatePassed']==passed
            save(out/'review.json',dict(passed=True,componentGatePassed=passed,queries=len(rows),historiesAudited=count,
                medianFixedWorkSpeedup=median,equalTimeComplete=complete,byPly=by_ply,seconds=time.monotonic()-began,
                scope='Closed data audit; no new samples or strength evidence'))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()
