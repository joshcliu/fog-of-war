"""Recover sealed results after the immutable-progress-file writer failed.

Never rerun inference. Preserve the original failed supervisor and output.
Requires every registered query and original-runtime audit to be complete."""
import argparse
from collections import defaultdict
from pathlib import Path
import statistics,sys,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.bridge_review import audit
from benchmarks.history_particles.guidance_artifact_review import endpoint_metrics


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            protocol=read(ROOT/plan['studyProtocol']);base=ROOT/protocol['output'];status=read(ROOT/plan['closedStatus'])
            assert not status['processPresent'] and status['state']['id']==protocol['id']
            assert status['state']['status']=='failed' and status['state']['exitCode']==1
            failure=read(base/'failure.json')
            assert 'FileExistsError' in failure['error'] and "save(out/'progress.json'" in failure['traceback']
            assert read(base/'contracts.json')['passed']
            assert read(base/'inputs-before.json')==protocol['hashes']
            assert {p:sha(ROOT/p) for p in protocol['hashes']}==protocol['hashes']
            rows=[read(ROOT/j['folder']/'summary.json') for j in protocol['jobs']];byid={r['id']:r for r in rows}
            assert len(rows)==len(byid)==len(protocol['jobs'])==120
            records=defaultdict(list);strata=defaultdict(lambda:defaultdict(list));histories=0;ledgers=0
            for job in protocol['jobs']:
                row=byid[job['id']];folder=ROOT/job['folder'];private=read(folder/'query.json');full=read(ROOT/job['private'])
                assert private['observations']==full['observations'][:job['ply']+1]
                assert private['ownMoves']=={p:m for p,m in full['ownMoves'].items() if int(p)<=job['ply']}
                replay=read(ROOT/protocol['truthReplays'][job['case']]);summary=read(folder/'summary.json')
                assert row['cpu']==summary['cpu'] and row['cpu'][0] in protocol['cpus']
                for budget in ('extended','wall'):
                    for arm in protocol['arms']:
                        key=budget+'-'+arm;export=read(folder/(key+'.json'));r=row['runs'][key];original=summary['runs'][key]
                        assert all(r[k]==v for k,v in original.items()) and original['passed']
                        if arm!='baseline':assert original['independentProposalChecks']
                        checked=audit(private,export,check_probabilities=False);histories+=checked['histories']
                        ledgers+=sum(len(g['rows']) for g in export.get('bridge',{}).get('generations',[]))
                        for k,v in endpoint_metrics(private,export,replay,full).items():
                            r[k]=v
                        allowance=job['extendedSeconds'] if budget=='extended' else job['seconds']
                        assert r['seconds']<=allowance+.5 and r['maxSliceSeconds']<=job['sliceSeconds']+.5
                        assert r['state']==export['state'];records[key].append(r);strata[job['ply']][key].append(r)
            # Derive metrics only after all worker processes have closed. The
            # frozen study's aggregation is compared against independent checks.
            from benchmarks.history_particles.bridge_study import summarize
            gate=summarize(rows,protocol['arms'])
            save(out/'results.json',rows);save(out/'gate.json',gate)
            for key,items in records.items():
                agg=gate['aggregates'][key]
                assert agg['counts']=={s:sum(r['state']==s for r in items) for s in ('complete','exhausted','running')}
                for metric in ('hiddenBrier','occupiedBrier','emptyBrier','nextObservationSupport'):
                    assert abs(agg[metric]-statistics.mean(r[metric] for r in items if r[metric] is not None))<1e-10
                assert agg['actualEndpoints']==sum(r['actualEndpointPresent'] for r in items)
                assert agg['lateComplete']==sum(r['state']=='complete' for r in strata[48][key])
            a=gate['aggregates']['wall-baseline'];b=gate['aggregates']['wall-twisted']
            checks=dict(atLeastSixExtraComplete=b['counts']['complete']>=a['counts']['complete']+6,
                atLeastOneLateComplete=b['lateComplete']>=1,hiddenBrierGainAtLeast5Percent=b['hiddenBrier']<=.95*a['hiddenBrier'],
                occupiedNoRegression=b['occupiedBrier']<=a['occupiedBrier'],emptyNoRegression=b['emptyBrier']<=a['emptyBrier'])
            assert gate['checks']==checks and gate['developmentGate']==all(checks.values())
            assert gate['playingGames']==0 and not gate['strengthQualified'] and not gate['heldOutQualified']
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            save(out/'review.json',dict(passed=True,hashesChecked=len(plan['hashes']),pathRecords=histories,
                generationLedgerEntries=ledgers,developmentGate=gate['developmentGate'],checks=checks,
                originalRunnerFailurePreserved=True,inferenceReruns=0,sealedQueries=120,
                originalLinuxProposalRecomputation=True,localSampling=False,localNativeExecution=False,
                byPly={str(p):{k:{s:sum(r['state']==s for r in v) for s in ('complete','exhausted','running')} for k,v in g.items()} for p,g in strata.items()},
                seconds=time.monotonic()-start))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()
