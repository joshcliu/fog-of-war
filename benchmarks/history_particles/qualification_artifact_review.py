"""Post-seal review of frozen history-guidance qualification and group gates."""
import argparse
from collections import defaultdict
from pathlib import Path
import random
import statistics
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.guidance_artifact_review import structural,endpoint_metrics


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            protocol=read(ROOT/plan['studyProtocol']);base=ROOT/protocol['output'];status=read(ROOT/plan['closedStatus'])
            assert status['state']['id']==protocol['id'] and not status['processPresent']
            assert status['state']['status']=='completed' and status['state']['exitCode']==0
            assert read(base/'terminal.json')['provenancePassed']
            assert read(base/'inputs-before.json')==read(base/'inputs-after.json')==protocol['hashes']
            assert {p:sha(ROOT/p) for p in protocol['hashes']}==protocol['hashes']
            selected={g['id']:g for g in read(ROOT/protocol['selection'])['selected']}
            selection_review=read(ROOT/protocol['selectionReview'])
            assert selection_review['passed'] and not selection_review['outcomesUsed']
            old_versions={tuple(v) for v in selection_review['oldVersions']}
            assert len(selected)==20 and len({g['family'] for g in selected.values()})==20
            for game in selected.values():
                assert all((v['team'],v['version']) not in old_versions for v in game['versions'].values())
                assert sha(ROOT/game['path'])==game['sha256']
            rows=read(base/'results.json');by_id={r['id']:r for r in rows};assert len(rows)==len(by_id)==len(protocol['jobs'])==120
            contracts=read(base/'contracts.json');assert contracts['passed'] and len(contracts['fixtures'])==40
            records=defaultdict(list);groups=defaultdict(list);histories=0;strata={}
            for job in protocol['jobs']:
                folder=ROOT/job['folder'];private=read(folder/'query.json');full=read(ROOT/job['private'])
                assert private['observations']==full['observations'][:job['ply']+1]
                assert private['ownMoves']=={p:m for p,m in full['ownMoves'].items() if int(p)<=job['ply']}
                row=by_id[job['id']];summary=read(folder/'summary.json');replay=read(ROOT/protocol['truthReplays'][job['case']])
                assert row['family']==job['family']==selected[job['gameId']]['family']
                assert row['gameId']==job['gameId']==replay['id']
                assert row['cpu']==summary['cpu'] and row['cpu'][0] in protocol['cpus']
                groups[row['family']].append(row);exports={}
                for mode in ('fixed','wall'):
                    for arm in protocol['arms']:
                        key=mode+'-'+arm;export=read(folder/(key+'.json'));exports[key]=export
                        histories+=structural(private,export);r=row['runs'][key];original=summary['runs'][key]
                        assert original['passed'] and r['state']==export['state']
                        assert all(r[k]==v for k,v in original.items())
                        if export['histories']:assert original['targetAndProposalRecomputed'] and original['exactPrivateReplay']
                        for k,v in endpoint_metrics(private,export,replay,full).items():
                            assert (r[k] is None if v is None else abs(r[k]-v)<1e-10),(job['id'],key,k)
                        if mode=='wall':
                            assert r['seconds']<=job['seconds']+.5 and r['maxSliceSeconds']<=job['sliceSeconds']+.5
                            if export['state'] in ('complete','exhausted'):
                                clean=lambda d:{k:v for k,v in d.items() if k not in ('elapsed','expertGuidance')}
                                assert clean(export)==clean(exports['fixed-'+arm])
                            strata.setdefault(str(job['ply']),{}).setdefault(arm,[]).append(r)
                        records[key].append(r)
            assert len(groups)==20 and all(len(v)==6 for v in groups.values())
            gate=read(base/'gate.json')
            for key,items in records.items():
                agg=gate['aggregates'][key]
                assert agg['counts']=={s:sum(r['state']==s for r in items) for s in ('complete','exhausted','running')}
                for metric in ('hiddenBrier','occupiedBrier','emptyBrier','nextObservationSupport'):
                    assert abs(agg[metric]-statistics.mean(r[metric] for r in items if r[metric] is not None))<1e-10
                assert agg['actualEndpoints']==sum(r['actualEndpointPresent'] for r in items)
            families=sorted(groups);rng=random.Random(protocol['bootstrapSeed'])
            indices=[[rng.randrange(len(families)) for _ in families] for _ in range(protocol['bootstrapReplicates'])]
            baseline=gate['aggregates']['wall-baseline'];checks={}
            for arm in protocol['arms'][1:]:
                diff=[statistics.mean(r['runs']['wall-baseline']['hiddenBrier']-r['runs']['wall-'+arm]['hiddenBrier'] for r in groups[f]) for f in families]
                boot=sorted(sum(diff[i] for i in sample)/len(families) for sample in indices)
                interval=[boot[len(boot)//40],boot[len(boot)*39//40]]
                actual=gate['arms'][arm]
                assert all(abs(x-y)<1e-10 for x,y in zip(interval,actual['pairedFamilyBrierImprovement95']))
                candidate=gate['aggregates']['wall-'+arm];gain=1-candidate['hiddenBrier']/baseline['hiddenBrier']
                late=strata['48'][arm];late_complete=sum(r['state']=='complete' for r in late)
                expected=dict(completionNoRegression=candidate['counts']['complete']>=baseline['counts']['complete'],
                    hiddenBrierGainAtLeast5Percent=gain>=.05,occupiedNoRegression=candidate['occupiedBrier']<=baseline['occupiedBrier'],
                    emptyNoRegression=candidate['emptyBrier']<=baseline['emptyBrier'],pairedFamilyIntervalPositive=interval[0]>0,
                    atLeastHalfLateQueriesComplete=late_complete>=len(late)/2)
                assert actual['checks']==expected and actual['passed']==all(expected.values())
                assert actual['lateComplete']==late_complete and actual['lateTotal']==40
                checks[arm]=dict(passed=actual['passed'],relativeBrierGain=gain,interval=interval,lateComplete=late_complete)
            for role in ('proposal','prior'):
                assert gate[role+'HeldOutGate']==all(checks[role+str(i)]['passed'] for i in (1,2))
            assert not gate['strengthQualified'] and gate['playingGames']==0
            summaries={ply:{arm:dict(cases=len(items),complete=sum(r['state']=='complete' for r in items),
                exhausted=sum(r['state']=='exhausted' for r in items),incomplete=sum(r['state']=='running' for r in items),
                hiddenBrier=statistics.mean(r['hiddenBrier'] for r in items),actualEndpoints=sum(r['actualEndpointPresent'] for r in items))
                for arm,items in arms.items()} for ply,arms in strata.items()}
            save(out/'review.json',dict(passed=True,hashesChecked=len(plan['hashes']),historiesReplayed=histories,
                byPly=summaries,arms=checks,proposalHeldOutGate=gate['proposalHeldOutGate'],priorHeldOutGate=gate['priorHeldOutGate'],
                originalRuntimeProbabilityAuditsPassed=True,localNeuralInference=False,strengthQualified=False,seconds=time.monotonic()-start))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()
