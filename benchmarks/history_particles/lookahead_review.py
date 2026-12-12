"""Closed replay and independent gate arithmetic for exact lookahead."""
import argparse
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.lookahead_contracts import semantic
from benchmarks.history_particles.review import audit,truth_audit
from benchmarks.history_particles.study import read,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);began=time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            protocol=read(ROOT/plan['studyProtocol']);status=read(ROOT/plan['closedStatus'])
            assert status['processPresent'] is False and status['state']['id']==protocol['id']
            assert status['state']['status']=='completed' and status['state']['exitCode']==0
            base=ROOT/protocol['output'];assert read(base/'terminal.json')['provenancePassed']
            assert read(base/'inputs-before.json')==read(base/'inputs-after.json')==protocol['hashes']
            assert {p:sha(ROOT/p) for p in protocol['hashes']}==protocol['hashes']
            rows=read(base/'results.json');byid={r['id']:r for r in rows}
            assert len(rows)==len(byid)==len(protocol['jobs'])==36
            counts={mode:{arm:{state:0 for state in ('complete','exhausted','running')}
                for arm in ('baseline','lookahead')} for mode in ('fixed','wall')}
            histories=0;by_ply={};true_counts={}
            for job in protocol['jobs']:
                folder=ROOT/job['folder'];private=read(folder/'query.json');exports={}
                saved=read(folder/'summary.json');truth_saved=read(folder/'truth-audit.json')
                replay=read(ROOT/protocol['truthReplays'][job['case']]);row=byid[job['id']]
                for mode in ('fixed','wall'):
                    for arm in ('baseline','lookahead'):
                        key=mode+'-'+arm;value=read(folder/(key+'.json'));exports[key]=value
                        checked=audit(private,value);truth=truth_audit(private,value,replay)
                        assert truth==truth_saved[key]
                        assert all(row['runs'][key][k]==v for k,v in {**saved['runs'][key],**checked,**truth}.items())
                        if arm=='lookahead':
                            assert value['lookahead']['maximumObservedPly']==job['ply']
                            assert value['lookahead']['trials']>=value['lookahead']['rejected']
                        histories+=checked['histories'];counts[mode][arm][value['state']]+=1
                        true_counts[key]=true_counts.get(key,0)+truth['actualEndpointPresent']
                        if mode=='wall':
                            r=row['runs'][key]
                            assert r['seconds']<=job['seconds']+.5 and r['maxSliceSeconds']<=job['sliceSeconds']+.5
                            if value['state'] in ('complete','exhausted'):
                                assert semantic(value)==semantic(exports['fixed-'+arm])
                            group=by_ply.setdefault(str(job['ply']),{}).setdefault(arm,dict(cases=0,complete=0,exhausted=0,incomplete=0))
                            group['cases']+=1;group['complete']+=value['state']=='complete';group['exhausted']+=value['state']=='exhausted';group['incomplete']+=value['state']=='running'
            fewer=counts['fixed']['baseline']['exhausted']-counts['fixed']['lookahead']['exhausted']
            no_cost_regression=counts['wall']['lookahead']['complete']>=counts['wall']['baseline']['complete']
            gate=read(base/'gate.json');assert gate['mechanicsPassed'] and gate['counts']==counts
            assert gate['fewerFixedWorkExhaustions']==fewer
            assert gate['noEqualTimeCompletionRegression']==no_cost_regression
            assert gate['componentGatePassed']==(fewer>=4 and no_cost_regression)
            save(out/'review.json',dict(passed=True,componentGatePassed=gate['componentGatePassed'],
                historiesAudited=histories,counts=counts,byPly=by_ply,actualEndpoints=true_counts,
                seconds=time.monotonic()-began,scope='Sealed-output audit, not new samples or game strength'))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()
