"""Review sealed surrogate evidence without refitting or executing Linux code."""
import argparse,json,math,random,statistics,sys,time
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.bridge_review import audit
from benchmarks.history_particles.guidance_artifact_review import endpoint_metrics


def prediction_scores(labels,predictions,groups,constant):
    result={}
    for kind in ('all','zero','positive'):
        mask=np.ones(len(labels),dtype=bool)
        if kind=='zero':mask=labels<math.log(.01)+1e-5
        elif kind=='positive':mask=labels>=math.log(.01)+1e-5
        families=[]
        for group in sorted(set(groups.tolist())):
            selected=mask&(groups==group)
            if selected.any():
                y=labels[selected].astype(float);p=predictions[selected].astype(float)
                families.append((float(np.mean((p-y)**2)),float(np.mean((constant-y)**2)),float(np.mean(abs(p-y)))))
        assert families
        result[kind]=dict(rows=int(mask.sum()),families=len(families),
            mse=statistics.mean(f[0] for f in families),constantMse=statistics.mean(f[1] for f in families),
            mae=statistics.mean(f[2] for f in families))
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);began=time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            protocol=read(ROOT/plan['studyProtocol']);base=ROOT/protocol['output'];status=read(ROOT/plan['closedStatus'])
            assert not status['processPresent'] and status['state']['status']=='completed'
            assert status['state']['id']==protocol['id'] and status['state']['exitCode']==0
            assert read(base/'terminal.json')['provenancePassed'] and read(base/'contracts.json')['passed']
            assert read(base/'inputs-before.json')==read(base/'inputs-after.json')==protocol['hashes']
            assert {p:sha(ROOT/p) for p in protocol['hashes']}==protocol['hashes']
            selection=read(base/'selection.json');selected=selection['selected']
            assert len(selected)==len({g['family'] for g in selected})==188
            assert Counter(g['split'] for g in selected)==protocol['splitGames']
            assert selection==read(ROOT/plan['inputPreflight'])
            collection=read(base/'collection.json');assert len(collection)==176
            records={g['id']:g for g in selected};labels=[];groups=[];rows_count=0;teacher_checks=0
            train_sum=0.;train_count=0
            for index,item in enumerate(collection):
                assert item['game']==records[item['game']['id']] and item['passed']
                folder=ROOT/item['output'];assert sha(folder/'rows.json')==item['rowsSha256']
                assert sha(folder/'arrays.npz')==item['arraysSha256'] and sha(ROOT/item['game']['path'])==item['sourceSha256']
                rows=read(folder/'rows.json');assert len(rows)==item['rows']
                with np.load(folder/'arrays.npz',allow_pickle=False) as data:
                    y=data['labels'];assert len(y)==len(rows) and np.all(np.isfinite(y))
                    assert np.max(abs(y-np.log([r['potential'] for r in rows])))<1e-6
                    assert data['contexts'].shape[1:]==(51,8,8) and data['boards'].shape==(len(y),64)
                    assert data['boards'].max()<=12 and data['boards'].min()>=0
                    assert np.array_equal(data['indices'],[r['context'] for r in rows])
                    if item['game']['split']=='test':labels.extend(y);groups.extend([index]*len(y))
                    if item['game']['split']=='train':train_sum+=float(y.astype(float).sum());train_count+=len(y)
                assert item['teacherChecks']>=1
                rows_count+=len(rows);teacher_checks+=item['teacherChecks']
            fits=read(base/'fits.json');assert [(f['kind'],f['seed']) for f in fits]==[(kind,seed) for kind in ('additive','spatial') for seed in protocol['modelSeeds']]
            prediction_gates=[];recomputed=[]
            for fit in fits:
                checkpoint=ROOT/fit['checkpoint'];assert sha(checkpoint)==fit['checkpointSha256']
                payload=torch.load(checkpoint,map_location='cpu',weights_only=True)
                constant=payload['constant'];assert abs(constant-train_sum/train_count)<1e-5
                assert payload['kind']==fit['kind'] and payload['seed']==fit['seed'] and payload['epoch']==fit['selectedEpoch']
                folder=checkpoint.parent;epochs=[read(folder/f'epoch-{e:02d}.json') for e in range(1,protocol['epochs']+1)]
                assert min(epochs,key=lambda e:e['validation']['all']['mse'])['epoch']==fit['selectedEpoch']
                with np.load(folder/'test-predictions.npz',allow_pickle=False) as data:
                    assert np.array_equal(data['labels'],labels) and np.array_equal(data['groups'],groups)
                    assert np.isfinite(data['predictions']).all()
                    score=prediction_scores(data['labels'],data['predictions'],data['groups'],constant)
                for kind,metrics in score.items():
                    for key,value in metrics.items():assert abs(value-fit['test'][kind][key])<2e-6,(kind,key)
                checks=dict(allMse25PercentBetter=score['all']['mse']<=.75*score['all']['constantMse'],
                    logPotentialMaeAtMostHalf=score['all']['mae']<=.5,
                    zeroNoRegression=score['zero']['mse']<=score['zero']['constantMse'],
                    positiveNoRegression=score['positive']['mse']<=score['positive']['constantMse'])
                assert checks==fit['checks'] and all(checks.values())==fit['predictionGate']
                prediction_gates.append(all(checks.values()));recomputed.append(score)
            benches=read(base/'benchmarks.json');assert len(benches)==24
            speeds=defaultdict(list)
            for b in benches:
                assert b['passed'] and len(b['results'])==8 and b['cpu'][0] in protocol['cpus']
                for r in b['results']:
                    assert r['maximumProbabilityDiscrepancy']<2e-6
                    assert 0<r['contextSeconds']<=r['surrogateSeconds']
                    assert abs(r['speedup']-r['exactSeconds']/r['surrogateSeconds'])<1e-10
                    speeds[r['model']].append(r['speedup'])
            speedups=[statistics.median(speeds[i]) for i in range(4)]
            offline=read(base/'offline-gate.json');gate=read(base/'gate.json')
            assert offline['modelPredictionGates']==prediction_gates and offline['medianCpuSpeedups']==speedups
            spatial_admission=[prediction_gates[i+2] and speedups[i+2]>=4 and recomputed[i+2]['all']['mse']<=.9*recomputed[i]['all']['mse'] for i in range(2)]
            assert offline['spatialAdmission']==spatial_admission
            passed=all(spatial_admission)
            assert offline['offlineGate']==gate['offlineGate']==passed
            histories=0
            if passed:
                rows=read(base/'sampling-results.json');jobs=read(base/'sampling-jobs.json');assert len(rows)==len(jobs)==72
                byid={r['id']:r for r in rows};families=defaultdict(list)
                for job in jobs:
                    r=byid[job['id']];folder=ROOT/job['output'];private=read(folder/'private.json')
                    assert private==job['private'];original=read(folder/'summary.json')
                    replay=read(ROOT/job['path']);side=private['side']
                    full=dict(side=side,observations=[f[side] for f in replay['frames']],
                        ownMoves={str(f['ply']):f['move'] for f in replay['frames'][1:] if (f['ply']%2==1)==(side=='white')})
                    for arm in ('baseline','exact','additive1','additive2','spatial1','spatial2'):
                        export=read(folder/(arm+'.json'));e=r['runs'][arm];source=original['runs'][arm]
                        assert source['passed'] and all(e[k]==v for k,v in source.items())
                        if arm not in ('baseline','exact'):assert source['independentTorchProposalAudit']
                        checked=audit(private,export,check_probabilities=False);histories+=checked['histories']
                        independent=endpoint_metrics(private,export,replay,full)
                        for k,v in independent.items():
                            if isinstance(v,float):assert abs(v-e[k])<1e-9
                            else:assert v==e[k]
                        assert e['seconds']<=3.5 and e['maxSlice']<=.55 and e['state']==export['state']
                    families[r['family']].append(r)
                assert len(families)==12 and all(len(v)==6 for v in families.values())
                result=read(base/'sampling-gate.json');aggregates={}
                for arm in ('baseline','exact','additive1','additive2','spatial1','spatial2'):
                    values=[r['runs'][arm] for r in rows]
                    agg=dict(counts={s:sum(v['state']==s for v in values) for s in ('complete','exhausted','running')},
                        lateComplete=sum(r['ply']==48 and r['runs'][arm]['state']=='complete' for r in rows))
                    for metric in ('hiddenBrier','occupiedBrier','emptyBrier'):
                        agg[metric]=statistics.mean(v[metric] for v in values if v[metric] is not None)
                    for key,value in agg.items():assert value==result['aggregates'][arm][key]
                    aggregates[arm]=agg
                rng=random.Random(protocol['bootstrapSeed']);indices=[[rng.randrange(12) for _ in range(12)] for _ in range(10000)]
                control=aggregates['baseline'];decisions=[]
                for arm in ('spatial1','spatial2'):
                    c=aggregates[arm]
                    differences=[statistics.mean(r['runs']['baseline']['hiddenBrier']-r['runs'][arm]['hiddenBrier'] for r in group) for _,group in sorted(families.items())]
                    boot=sorted(statistics.mean(differences[i] for i in sample) for sample in indices);ci=[boot[250],boot[9750]]
                    checks=dict(fourExtraComplete=c['counts']['complete']>=control['counts']['complete']+4,
                        twoLateComplete=c['lateComplete']>=2,hiddenBrier5PercentBetter=c['hiddenBrier']<=.95*control['hiddenBrier'],
                        occupiedNoRegression=c['occupiedBrier']<=control['occupiedBrier'],emptyNoRegression=c['emptyBrier']<=control['emptyBrier'],
                        pairedFamilyIntervalPositive=ci[0]>0,
                        noCompletionRegressionVsAdditive=c['counts']['complete']>=aggregates['additive'+arm[-1]]['counts']['complete'],
                        noBrierRegressionVsAdditive=c['hiddenBrier']<=aggregates['additive'+arm[-1]]['hiddenBrier'])
                    assert result['models'][arm]['checks']==checks and result['models'][arm]['pairedFamilyBrierImprovement95']==ci
                    decisions.append(all(checks.values()))
                assert result['samplingGate']==gate['samplingGate']==all(decisions)
            else:assert not gate['samplerRun'] and not (base/'sampling').exists()
            assert gate['playingGames']==0 and not gate['strengthQualified']
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            save(out/'review.json',dict(passed=True,rowsChecked=rows_count,originalExactTeacherChecks=teacher_checks,
                provenancePins=len(protocol['hashes']),predictionScores=recomputed,offlineGate=passed,
                medianCpuSpeedups=speedups,samplingGate=gate.get('samplingGate'),histories=histories,
                refits=0,localNativeExecution=False,playingGames=0,seconds=time.monotonic()-began))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()
