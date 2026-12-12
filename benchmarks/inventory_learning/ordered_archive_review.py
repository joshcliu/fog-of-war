"""Independent boundary audit of a closed two-order development study.

No fitting, model selection, new inference or altered gates. The remote reviewer
already recomputed every likelihood and saved draw. This boundary checks the
closed artifact identities and independently reconstructs split/selection,
resource allocation, training-work counts and family-bootstrap gate arithmetic.
"""
import argparse
from datetime import datetime,timezone
import hashlib,json,math,signal,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read,sha,comparison,agrees


def require_closed(observation,identity):
    assert observation['processPresent'] is False,'Exact supervisor has not been verified absent'
    state=observation['state']
    assert state['id']==identity and state['status']=='completed' and state['exitCode']==0
    assert observation['terminal'] is not None and not observation['terminal']['failed']
    assert observation['terminal']['provenancePassed']
    assert not observation['failedAttempts'] and observation['failure'] is None


def gates(spec,nll,brier,baseline,invalid,latency):
    relative=brier['forward']['all']['gain']/baseline
    checks=dict(locationGain=relative>=spec['minimumRelativeBrierImprovement'] and brier['forward']['all']['interval95'][0]>0,
        calibration=all(brier[a][f]['gain']>=0 for a in ('raw','forward') for f in ('all','occupied')),
        likelihood=nll['gain']>=0,inventory=invalid==0,latency=latency<=spec['maximumCpuP95Seconds'])
    return relative,checks


def review(plan):
    study=read(ROOT/plan['studyProtocol']);folder=ROOT/study['output'];observation=read(ROOT/plan['closedStatus'])
    require_closed(observation,study['id'])
    terminal=read(folder/'terminal.json');assert terminal==observation['terminal']
    assert terminal['developmentOnly'] and not terminal['freshGeneralizationEvidence']
    assert not any(terminal[k] for k in ('strengthEvidence','automaticGames','defaultChanged'))
    assert read(folder/'protocol.json')==study
    pins={**study['hashes'],**study['remoteHashes']}
    assert read(folder/'inputs-before.json')==read(folder/'inputs-after.json')==pins
    for path,digest in study['hashes'].items():assert sha(ROOT/path)==digest,path
    artifacts={str(p.relative_to(ROOT)):sha(p) for p in folder.rglob('*') if p.is_file()}
    artifacts[plan['closedStatus']]=sha(ROOT/plan['closedStatus'])
    index=read(ROOT/study['dataIndex']);assert index['scope']==study['scope']
    original=read(ROOT/index['source']);assert sha(ROOT/index['source'])==index['sourceSha256']
    train={r['id']:r for r in original['games'] if r['split']=='train'}
    assert {r['id'] for r in index['games']}==set(train)
    groups=sorted({r['group'] for r in train.values()},key=lambda g:hashlib.sha256((str(index['splitSeed'])+'|'+g).encode()).hexdigest())
    partitions={s:{r['group'] for r in index['games'] if r['split']==s} for s in ('fit','development')}
    boundary=study['dataCounts']['developmentFamilies']
    assert partitions['development']==set(groups[:boundary]) and partitions['fit']==set(groups[boundary:])
    assert not partitions['fit']&partitions['development']
    sizes={}
    for row in index['games']:
        assert row['originalSplit']=='train' and row['group']==train[row['id']]['group'] and row['streams']==train[row['id']]['streams']
        n=0
        for item in row['streams']:
            assert sha(ROOT/item['path'])==item['sha256']
            if row['split']=='fit':
                with np.load(ROOT/item['path'],allow_pickle=False) as data:n+=len(data['decisions'])
        if row['split']=='fit':sizes[row['id']]=n
    opened={split:{s['path']:s['sha256'] for r in index['games'] if r['split']==split for s in r['streams']} for split in ('fit','development')}
    for split in ('fit','development'):
        assert len(partitions[split])==study['dataCounts'][split+'Families']
        assert sum(r['split']==split for r in index['games'])==study['dataCounts'][split+'Games']
    arms=('raw','forward','mixture');seeds=study['fit']['seeds'];epochs=study['fit']['epochs']
    assert study['arms']==list(arms) and len(set(seeds))==2 and epochs==24
    names={f'{a}-{s}' for a in arms for s in seeds}
    sealed=read(folder/'sealed-models.json');remote=read(folder/'review/result.json')
    assert set(sealed)==set(remote['models'])==names
    assert remote['integrityPassed'] and remote['developmentOnly'] and not remote['freshGeneralizationEvidence']
    assert not remote['automaticGames'] and not remote['modelIntegration']
    allocation=read(folder/'resource-allocation.json');lanes=allocation['lanes'];flat=[cpu for lane in lanes for cpu in lane]
    assert len(flat)==len(set(flat)) and 1<=len(lanes)<=study['resources']['maximumWorkers']
    assert all(len(lane)==study['resources']['logicalCpusPerLane'] for lane in lanes)
    assert allocation['torchThreadsPerWorker']==study['resources']['torchThreads']==1
    available=allocation['gpuQuery']['available'][:min(study['resources']['gpuMaximum'],len(lanes))]
    workers=names|{'evaluate-'+k for k in names}|{'cpu-contract-worker','review'}|{f'gpu-contract-worker-{i}' for i in range(len(available))}
    assert {p.parent.name for p in folder.glob('*/execution.json')}==workers
    assert read(folder/'cpu-contract.json')['passed']
    probes=[]
    for i,uuid in enumerate(available):
        c=read(folder/f'gpu-contract-{i}.json');assert c['passed'] and c['gpuProbe']['passed']
        assert c['contractSeed']==study['contractSeed'] and c['originalTrainingFixturesOnly']
        probe=c['gpuProbe'];assert probe['noOptimizer'] and probe['originalTrainingFixturesOnly']
        assert probe['peakGpuAllocatedBytes']<=study['resources']['gpuAllocationGiBPerWorker']*1024**3
        assert set(probe['arms'])==set(arms)
        for values in probe['arms'].values():
            assert values['exactGpuRepeat']
            for device,values_ in values['seconds'].items():
                assert device in ('cpu','cuda') and len(values_)==8 and min(values_)>0
                assert values['median'][device]==float(np.median(values_))
        probes.append(probe)
        assert read(folder/f'gpu-contract-worker-{i}/execution.json')['gpuUuid']==uuid
    cpu=max(p['arms'][a]['median']['cpu'] for p in probes for a in arms) if probes else None
    gpu=max(p['arms'][a]['median']['cuda'] for p in probes for a in arms) if probes else None
    enabled=bool(probes) and math.ceil(len(names)/len(available))*gpu<=.8*math.ceil(len(names)/len(lanes))*cpu
    assert allocation['maximumCpuBatchSeconds']==cpu and allocation['maximumGpuBatchSeconds']==gpu
    assert allocation['device']==('cuda' if enabled else 'cpu') and allocation['selected']==(available if enabled else [])
    assert allocation['workers']==(len(available) if enabled else min(len(names),len(lanes)))
    executions=[]
    for path in folder.glob('*/execution.json'):
        e=read(path);assert e['ok'] and e['returncode']==0 and e['error'] is None,path
        assert e['peakRssBytes']<=study['resources']['workerRssGiB']*1024**3
        assert e['cpus'] in lanes and e['seconds']>0
        limit=600 if 'contract-worker' in path.parent.name else study['fit']['workerWallSeconds'] if path.parent.name in names else 3600
        assert e['seconds']<=limit+2
        executions.append(str(path.relative_to(ROOT)))
    expected_counts={}
    for epoch in range(1,epochs+1):
        count=[0,0];decisions=[0,0]
        for name,n in sizes.items():
            d=(int(hashlib.sha256(name.encode()).hexdigest()[:8],16)+epoch)%2
            count[d]+=1;decisions[d]+=n
        expected_counts[epoch]=(count,decisions)
    summaries={}
    for seed in seeds:
        for arm in arms:
            name=f'{arm}-{seed}';fit=read(folder/name/'result.json')
            assert fit['openedDataFiles']==opened['fit'] and fit['developmentFilesOpened']==0
            assert fit['selectionRule']=='fixed-final-epoch' and fit['device']==allocation['device']
            execution=read(folder/name/'execution.json')
            assert execution['command'][execution['command'].index('--device')+1]==allocation['device']
            assert execution['gpuUuid'] in available if enabled else execution['gpuUuid'] is None
            assert [e['epoch'] for e in fit['epochs']]==list(range(1,epochs+1))
            for e in fit['epochs']:
                assert sha(ROOT/e['checkpoint'])==e['sha256']
                count,decisions=expected_counts[e['epoch']] if arm=='mixture' else ([len(sizes),0],[sum(sizes.values()),0])
                assert e['directionGameCounts']==count and e['directionDecisionCounts']==decisions
                assert e['optimizerSteps']==math.ceil(len(sizes)/study['fit']['batchGames'])
            if arm=='mixture':
                assert [sum(e['directionDecisionCounts'][d] for e in fit['epochs']) for d in (0,1)]==[sum(sizes.values())*epochs//2]*2
            assert sha(folder/name/'initial.pt')==fit['initialSha256']
            assert fit['selected']==fit['epochs'][-1]==sealed[name]
            ef=folder/('evaluate-'+name);result=read(ef/'result.json')
            assert result['selected']==sealed[name] and result['openedDataFiles']==opened['development']
            assert result['arm']==arm and result['seed']==seed and read(ef/'execution.json')['gpuUuid'] is None
            assert sha(ef/'draws.npz')==result['drawsSha256']
            loss=read(ef/'development-likelihoods.json')
            assert [r['id'] for r in loss]==[r['id'] for r in index['games'] if r['split']=='development']
            assert result['postNll']==float(np.mean([r['values']['post'] for r in loss if r['values']['post'] is not None]))
            times=[r['seconds'] for r in result['latency']]
            assert len(times)==study['evaluation']['latencyContexts']*study['evaluation']['latencyRepeats'] and min(times)>0
            assert result['latencyP95Seconds']==float(np.percentile(times,95))
            audit=remote['models'][name];assert audit['postNll']==result['postNll'] and audit['samples']['contexts']==result['sampledContexts']
            assert audit['samples']['invalidInventories']==result['invalidInventories']
            if arm!='raw':assert result['invalidInventories']==0
            rows=read(ef/'development-samples.json');summaries[name]={k:result[k] for k in ('postNll','latencyP95Seconds','sampledContexts','invalidInventories')}
            summaries[name]['brier']={field:float(np.mean([r['values'][field] for r in rows if r['values'][field] is not None])) for field in ('all','occupied','early','late')}
    spec=study['evaluation'];decisions={}
    def path(a,s,suffix):return folder/f'evaluate-{a}-{s}'/suffix
    for seed in seeds:
        expected=remote['comparisons'][str(seed)]
        nll=comparison(read(path('mixture',seed,'development-likelihoods.json')),read(path('forward',seed,'development-likelihoods.json')),'post',spec['bootstrapSeed'],spec['bootstrapDraws']);agrees(nll,expected['nll'])
        brier={}
        for arm in ('raw','forward'):
            brier[arm]={}
            for field in ('all','occupied','early','late'):
                v=comparison(read(path('mixture',seed,'development-samples.json')),read(path(arm,seed,'development-samples.json')),field,spec['bootstrapSeed'],spec['bootstrapDraws'])
                agrees(v,expected['brier'][arm][field]);brier[arm][field]=v
        candidate=summaries[f'mixture-{seed}'];relative,checks=gates(spec,nll,brier,summaries[f'forward-{seed}']['brier']['all'],candidate['invalidInventories'],candidate['latencyP95Seconds'])
        assert abs(relative-expected['relativeBrierImprovement'])<1e-12 and checks==expected['gates'] and all(checks.values())==expected['passed']
        decisions[str(seed)]=dict(passed=all(checks.values()),gates=checks,relativeBrierImprovement=relative,nll=nll,brier=brier)
    passed=all(x['passed'] for x in decisions.values());assert passed==remote['developmentGatePassed']==terminal['developmentGatePassed']
    for path,digest in artifacts.items():assert sha(ROOT/path)==digest,path
    return dict(integrityPassed=True,developmentGatePassed=passed,comparisons=decisions,models=summaries,
        localInputPins=len(study['hashes']),remoteInputPins=len(study['remoteHashes']),closedArtifactPins=artifacts,
        workerExecutions=len(executions),originalTrainingOnly=True,frozenFamilySplitPassed=True,
        fixedFinalEpochSelectionPassed=True,matchedTrainingCountsPassed=True,bootstrapAndGateArithmeticPassed=True,
        supervisorVerifiedAbsent=True,developmentOnly=True,freshGeneralizationEvidence=False,strengthEvidence=False,
        automaticGames=False,defaultChanged=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Closed order archive review wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            (out/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
            result=review(plan);result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            (out/'review.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
            print(json.dumps({k:v for k,v in result.items() if k!='closedArtifactPins'},indent=2))
    except BaseException as error:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(error),traceback=traceback.format_exc()),indent=2)+'\n');raise
    finally:signal.alarm(0)
