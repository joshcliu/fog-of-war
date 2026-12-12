"""Audit the closed development archive without fitting or selecting models."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read,sha,comparison,agrees


def review(plan):
    study=read(ROOT/plan['studyProtocol']);folder=ROOT/study['output']
    observation=read(ROOT/plan['closedStatus'])
    assert observation['processPresent'] is False and observation['state']['id']==study['id']
    assert observation['state']['status']=='completed' and observation['state']['exitCode']==0
    terminal=read(folder/'terminal.json')
    assert terminal==observation['terminal'] and not terminal['failed'] and terminal['provenancePassed']
    assert terminal['developmentOnly'] and not terminal['freshGeneralizationEvidence']
    assert not any(terminal[k] for k in ('strengthEvidence','automaticGames','defaultChanged'))
    assert read(folder/'protocol.json')==study
    pins={**study['hashes'],**study['remoteHashes']}
    assert read(folder/'inputs-before.json')==read(folder/'inputs-after.json')==pins
    for name,digest in study['hashes'].items():assert sha(ROOT/name)==digest,name
    artifact_pins={str(p.relative_to(ROOT)):sha(p) for p in folder.rglob('*') if p.is_file()}
    artifact_pins[plan['closedStatus']]=sha(ROOT/plan['closedStatus'])
    index=read(ROOT/study['dataIndex']);assert index['scope']==study['scope']
    original=read(ROOT/index['source']);assert sha(ROOT/index['source'])==index['sourceSha256']
    train={r['id']:r for r in original['games'] if r['split']=='train'}
    assert {r['id'] for r in index['games']}==set(train)
    partitions={s:{r['group'] for r in index['games'] if r['split']==s} for s in ('fit','development')}
    assert not partitions['fit']&partitions['development']
    # Reconstruct the registered split, not merely its declared counts.
    import hashlib
    groups=sorted({r['group'] for r in train.values()},key=lambda g:hashlib.sha256((str(index['splitSeed'])+'|'+g).encode()).hexdigest())
    assert partitions['development']==set(groups[:study['dataCounts']['developmentFamilies']])
    assert partitions['fit']==set(groups[study['dataCounts']['developmentFamilies']:])
    for r in index['games']:
        assert r['originalSplit']=='train' and r['group']==train[r['id']]['group']
        assert r['streams']==train[r['id']]['streams']
        for stream in r['streams']:assert sha(ROOT/stream['path'])==stream['sha256']
    opened={split:{s['path']:s['sha256'] for r in index['games'] if r['split']==split for s in r['streams']}
            for split in ('fit','development')}
    for split in ('fit','development'):
        assert len(partitions[split])==study['dataCounts'][split+'Families']
        assert sum(r['split']==split for r in index['games'])==study['dataCounts'][split+'Games']
    selected=read(folder/'sealed-models.json');remote=read(folder/'review/result.json')
    assert remote['integrityPassed'] and remote['developmentOnly'] and not remote['freshGeneralizationEvidence']
    assert not any(remote[k] for k in ('strengthEvidence','automaticGames','defaultChanged'))
    keys={f'{arm}-{seed}' for seed in study['fit']['seeds'] for arm in ('raw','budget','spatial')}
    assert set(selected)==set(remote['models'])==keys
    allocation=read(folder/'resource-allocation.json')
    assert allocation['device'] in ('cpu','cuda') and allocation['torchThreadsPerWorker']==1
    lanes=allocation['lanes'];flat=[cpu for lane in lanes for cpu in lane]
    assert len(flat)==len(set(flat)) and 1<=len(lanes)<=study['resources']['maximumWorkers']
    available=allocation['gpuQuery']['available'][:min(4,len(lanes))]
    expected_workers=keys|{'evaluate-'+key for key in keys}|{'cpu-contract-worker','review'}|{f'gpu-contract-worker-{i}' for i in range(len(available))}
    actual_workers={p.parent.name for p in folder.glob('*/execution.json')}
    assert actual_workers==expected_workers
    assert read(folder/'cpu-contract.json')['passed']
    probes=[]
    for i,uuid in enumerate(available):
        c=read(folder/f'gpu-contract-{i}.json');assert c['passed'] and c['gpuProbe']['passed']
        assert c['contractSeed']==study['contractSeed'] and c['originalTrainingFixturesOnly']
        probe=c['gpuProbe'];assert probe['noOptimizer'] and probe['originalTrainingFixturesOnly']
        assert probe['peakGpuAllocatedBytes']<=study['resources']['gpuAllocationGiBPerWorker']*1024**3
        for arm,m in probe['arms'].items():
            assert arm in ('raw','budget','spatial') and m['exactGpuRepeat']
            for device,values in m['seconds'].items():
                assert device in ('cpu','cuda') and len(values)==8 and min(values)>0
                assert m['median'][device]==float(np.median(values))
        probes.append(probe)
        assert read(folder/f'gpu-contract-worker-{i}/execution.json')['gpuUuid']==uuid
    cpu=max(p['arms'][arm]['median']['cpu'] for p in probes for arm in ('raw','budget','spatial')) if probes else None
    gpu=max(p['arms'][arm]['median']['cuda'] for p in probes for arm in ('raw','budget','spatial')) if probes else None
    import math
    enabled=bool(probes) and math.ceil(6/len(available))*gpu<=.8*math.ceil(6/len(lanes))*cpu
    assert allocation['maximumCpuBatchSeconds']==cpu and allocation['maximumGpuBatchSeconds']==gpu
    assert allocation['device']==('cuda' if enabled else 'cpu')
    assert allocation['selected']==(available if enabled else [])
    assert allocation['workers']==(len(available) if enabled else len(lanes))
    executions=[]
    for path in folder.glob('*/execution.json'):
        e=read(path);assert e['ok'] and e['returncode']==0 and e['error'] is None,path
        assert e['peakRssBytes']<=study['resources']['workerRssGiB']*1024**3
        assert e['cpus'] in lanes and e['seconds']>0
        limit=600 if 'contract-worker' in path.parent.name else study['fit']['workerWallSeconds'] if path.parent.name in keys else 3600
        assert e['seconds']<=limit+2
        executions.append(str(path.relative_to(ROOT)))
    assert len(executions)==2+len(available)+3*len(study['fit']['seeds'])*2
    summaries={}
    for seed in study['fit']['seeds']:
        for arm in ('raw','budget','spatial'):
            key=f'{arm}-{seed}';fit=read(folder/key/'result.json')
            assert fit['openedDataFiles']==opened['fit'] and fit['developmentFilesOpened']==0
            assert fit['selectionRule']=='fixed-final-epoch'
            assert fit['device']==allocation['device']
            modes=dict(attention_enabled=arm=='spatial',use_budget=arm!='raw')
            assert fit['modes']==modes
            execution=read(folder/key/'execution.json')
            assert execution['command'][execution['command'].index('--device')+1]==allocation['device']
            if enabled:assert execution['gpuUuid'] in available
            else:assert execution['gpuUuid'] is None
            assert [x['epoch'] for x in fit['epochs']]==list(range(1,study['fit']['epochs']+1))
            for epoch in fit['epochs']:assert sha(ROOT/epoch['checkpoint'])==epoch['sha256']
            assert sha(folder/key/'initial.pt')==fit['initialSha256']
            chosen=fit['epochs'][-1];assert chosen==selected[key]==fit['selected']
            ef=folder/('evaluate-'+key);result=read(ef/'result.json')
            assert result['selected']==chosen and result['openedDataFiles']==opened['development'] and result['modes']==modes
            assert read(ef/'execution.json')['gpuUuid'] is None
            assert sha(ef/'draws.npz')==result['drawsSha256']
            losses=read(ef/'development-likelihoods.json')
            assert [r['id'] for r in losses]==[r['id'] for r in index['games'] if r['split']=='development']
            assert result['postNll']==float(np.mean([r['values']['post'] for r in losses if r['values']['post'] is not None]))
            times=[r['seconds'] for r in result['latency']]
            assert len(times)==study['evaluation']['latencyContexts']*study['evaluation']['latencyRepeats']
            assert min(times)>0 and float(np.percentile(times,95))==result['latencyP95Seconds']
            audit=remote['models'][key]
            assert audit['postNll']==result['postNll']
            assert audit['samples']['contexts']==result['sampledContexts']
            assert audit['samples']['invalidInventories']==result['invalidInventories']
            if arm!='raw':assert result['invalidInventories']==0
            draws=read(ef/'development-samples.json')
            summaries[key]={k:result[k] for k in ('postNll','latencyP95Seconds','sampledContexts','invalidInventories')}
            summaries[key]['brier']={f:float(np.mean([r['values'][f] for r in draws if r['values'][f] is not None]))
                                     for f in ('all','occupied','early','late')}
    spec=study['evaluation'];decisions={}
    for seed in study['fit']['seeds']:
        ca=folder/f'evaluate-spatial-{seed}';cb=folder/f'evaluate-budget-{seed}'
        nll=comparison(read(ca/'development-likelihoods.json'),read(cb/'development-likelihoods.json'),
                       'post',spec['bootstrapSeed'],spec['bootstrapDraws'])
        expected=remote['comparisons'][str(seed)];agrees(nll,expected['nll'])
        relative=nll['gain']/summaries[f'budget-{seed}']['postNll']
        assert abs(relative-expected['relativeNllImprovement'])<1e-12
        brier={}
        for arm in ('raw','budget'):
            control=folder/f'evaluate-{arm}-{seed}';brier[arm]={}
            for field in ('all','occupied','early','late'):
                value=comparison(read(ca/'development-samples.json'),read(control/'development-samples.json'),field,
                                 spec['bootstrapSeed'],spec['bootstrapDraws'])
                agrees(value,expected['brier'][arm][field]);brier[arm][field]=value
        gates=dict(likelihood=relative>=spec['minimumRelativeNllImprovement'],interval=nll['interval95'][0]>0,
                   calibration=all(x[f]['gain']>=0 for x in brier.values() for f in ('all','occupied')),
                   latency=summaries[f'spatial-{seed}']['latencyP95Seconds']<=spec['maximumCpuP95Seconds'])
        assert gates==expected['gates'] and all(gates.values())==expected['passed']
        decisions[str(seed)]=dict(passed=all(gates.values()),gates=gates,relativeNllImprovement=relative,nll=nll,brier=brier)
    passed=all(x['passed'] for x in decisions.values())
    assert passed==remote['developmentGatePassed']==terminal['developmentGatePassed']
    for name,digest in artifact_pins.items():assert sha(ROOT/name)==digest,name
    return dict(integrityPassed=True,developmentGatePassed=passed,comparisons=decisions,models=summaries,
        localInputPins=len(study['hashes']),remoteInputPins=len(study['remoteHashes']),closedArtifactPins=artifact_pins,
        workerExecutions=len(executions),originalTrainingOnly=True,frozenFamilySplitPassed=True,
        fixedEpochSelectionPassed=True,bootstrapAndGateArithmeticPassed=True,supervisorVerifiedAbsent=True,
        developmentOnly=True,freshGeneralizationEvidence=False,strengthEvidence=False,automaticGames=False,defaultChanged=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    output=ROOT/plan['output'];output.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Closed archive review wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            (output/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
            result=review(plan);result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            (output/'review.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
            print(json.dumps({k:v for k,v in result.items() if k!='closedArtifactPins'},indent=2))
    except BaseException as error:
        (output/'failure.json').write_text(json.dumps(dict(error=repr(error),traceback=traceback.format_exc()),indent=2)+'\n')
        raise
    finally:signal.alarm(0)
