"""Independent closed-archive review of the fixed optimization-budget study."""
import argparse
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read, sha, comparison, agrees


def review(plan):
    study = read(ROOT / plan['studyProtocol']); folder = ROOT / study['output']
    observation = read(ROOT / plan['closedStatus'])
    assert observation['processPresent'] is False and observation['state']['id'] == study['id']
    assert observation['state']['status'] == 'completed' and observation['state']['exitCode'] == 0
    terminal = read(folder / 'terminal.json')
    assert terminal == observation['terminal'] and not terminal['failed'] and terminal['provenancePassed']
    assert terminal['developmentOnly'] and not terminal['freshGeneralizationEvidence']
    assert not any(terminal[k] for k in ('strengthEvidence', 'automaticGames', 'defaultChanged'))
    assert read(folder / 'protocol.json') == study
    pins = {**study['hashes'], **study['remoteHashes']}
    assert read(folder / 'inputs-before.json') == read(folder / 'inputs-after.json') == pins
    for name, digest in study['hashes'].items(): assert sha(ROOT / name) == digest, name
    artifacts = {str(p.relative_to(ROOT)): sha(p) for p in folder.rglob('*') if p.is_file()}
    artifacts[plan['closedStatus']] = sha(ROOT / plan['closedStatus'])
    index = read(ROOT / study['dataIndex']); assert index['scope'] == study['scope']
    original = read(ROOT / index['source']); assert sha(ROOT / index['source']) == index['sourceSha256']
    train = {r['id']: r for r in original['games'] if r['split'] == 'train'}
    assert {r['id'] for r in index['games']} == set(train)
    partitions = {s: {r['group'] for r in index['games'] if r['split'] == s} for s in ('fit', 'development')}
    assert not partitions['fit'] & partitions['development']
    groups = sorted({r['group'] for r in train.values()},
        key=lambda g: hashlib.sha256((str(index['splitSeed'])+'|'+g).encode()).hexdigest())
    boundary = study['dataCounts']['developmentFamilies']
    assert partitions['development'] == set(groups[:boundary]) and partitions['fit'] == set(groups[boundary:])
    for row in index['games']:
        assert row['originalSplit'] == 'train' and row['group'] == train[row['id']]['group']
        assert row['streams'] == train[row['id']]['streams']
        for stream in row['streams']: assert sha(ROOT / stream['path']) == stream['sha256']
    opened = {split: {s['path']:s['sha256'] for r in index['games'] if r['split'] == split for s in r['streams']}
              for split in ('fit', 'development')}
    for split in ('fit', 'development'):
        assert len(partitions[split]) == study['dataCounts'][split+'Families']
        assert sum(r['split'] == split for r in index['games']) == study['dataCounts'][split+'Games']
    arms = ('raw', 'budget'); epochs = study['snapshotEpochs']; seeds = study['fit']['seeds']
    assert list(study['arms']) == list(arms) and epochs == [8, 24] and study['fit']['epochs'] == 24
    def name(arm, seed, epoch): return f'{arm}-{seed}-e{epoch:02d}'
    fit_keys = {f'{a}-{s}' for a in arms for s in seeds}
    eval_keys = {name(a, s, e) for a in arms for s in seeds for e in epochs}
    sealed = read(folder / 'sealed-models.json'); remote = read(folder / 'review/result.json')
    assert set(sealed) == set(remote['models']) == eval_keys
    assert remote['integrityPassed'] and remote['developmentOnly'] and not remote['freshGeneralizationEvidence']
    assert remote['fixedSnapshotEpochs'] == epochs and remote['pairedInitializations'] == seeds
    assert not any(remote[k] for k in ('strengthEvidence', 'automaticGames', 'defaultChanged'))
    allocation = read(folder / 'resource-allocation.json'); lanes = allocation['lanes']
    flat = [cpu for lane in lanes for cpu in lane]
    assert len(flat) == len(set(flat)) and 1 <= len(lanes) <= study['resources']['maximumWorkers']
    assert allocation['torchThreadsPerWorker'] == 1
    available = allocation['gpuQuery']['available'][:min(4, len(lanes))]
    expected_workers = fit_keys | {'evaluate-'+k for k in eval_keys} | {'cpu-contract-worker', 'review'} | {
        f'gpu-contract-worker-{i}' for i in range(len(available))}
    actual_workers = {p.parent.name for p in folder.glob('*/execution.json')}
    assert actual_workers == expected_workers
    assert read(folder / 'cpu-contract.json')['passed']
    probes = []
    for i, uuid in enumerate(available):
        c = read(folder / f'gpu-contract-{i}.json'); assert c['passed'] and c['gpuProbe']['passed']
        assert c['contractSeed'] == study['contractSeed'] and c['originalTrainingFixturesOnly']
        probe = c['gpuProbe']; assert probe['noOptimizer'] and probe['originalTrainingFixturesOnly']
        assert probe['peakGpuAllocatedBytes'] <= study['resources']['gpuAllocationGiBPerWorker'] * 1024**3
        for arm, values in probe['arms'].items():
            assert arm in ('raw', 'budget', 'spatial') and values['exactGpuRepeat']
            for device, timings in values['seconds'].items():
                assert device in ('cpu', 'cuda') and len(timings) == 8 and min(timings) > 0
                assert values['median'][device] == float(np.median(timings))
        probes.append(probe)
        assert read(folder / f'gpu-contract-worker-{i}/execution.json')['gpuUuid'] == uuid
    cpu = max(p['arms'][a]['median']['cpu'] for p in probes for a in arms) if probes else None
    gpu = max(p['arms'][a]['median']['cuda'] for p in probes for a in arms) if probes else None
    n = len(fit_keys)
    enabled = bool(probes) and math.ceil(n/len(available))*gpu <= .8*math.ceil(n/len(lanes))*cpu
    assert allocation['maximumCpuBatchSeconds'] == cpu and allocation['maximumGpuBatchSeconds'] == gpu
    assert allocation['device'] == ('cuda' if enabled else 'cpu')
    assert allocation['selected'] == (available if enabled else [])
    assert allocation['workers'] == (len(available) if enabled else min(n, len(lanes)))
    executions = []
    for path in folder.glob('*/execution.json'):
        e = read(path); assert e['ok'] and e['returncode'] == 0 and e['error'] is None, path
        assert e['peakRssBytes'] <= study['resources']['workerRssGiB'] * 1024**3
        assert e['cpus'] in lanes and e['seconds'] > 0
        limit = 600 if 'contract-worker' in path.parent.name else study['fit']['workerWallSeconds'] if path.parent.name in fit_keys else 3600
        assert e['seconds'] <= limit + 2
        executions.append(str(path.relative_to(ROOT)))
    summaries = {}
    for seed in seeds:
        for arm in arms:
            fit_key = f'{arm}-{seed}'; fit = read(folder / fit_key / 'result.json')
            modes = dict(attention_enabled=False, use_budget=arm == 'budget')
            assert fit['openedDataFiles'] == opened['fit'] and fit['developmentFilesOpened'] == 0
            assert fit['selectionRule'] == 'fixed-final-epoch' and fit['modes'] == modes
            assert fit['device'] == allocation['device']
            execution = read(folder / fit_key / 'execution.json')
            assert execution['command'][execution['command'].index('--device')+1] == allocation['device']
            assert execution['gpuUuid'] in available if enabled else execution['gpuUuid'] is None
            assert [x['epoch'] for x in fit['epochs']] == list(range(1, 25))
            for item in fit['epochs']: assert sha(ROOT / item['checkpoint']) == item['sha256']
            assert sha(folder / fit_key / 'initial.pt') == fit['initialSha256']
            assert fit['selected'] == fit['epochs'][-1]
            for epoch in epochs:
                k = name(arm, seed, epoch); chosen = sealed[k]
                assert chosen == fit['epochs'][epoch-1]
                assert read(folder / f'epoch-{epoch:02d}/sealed-models.json')[fit_key] == chosen
                ef = folder / ('evaluate-'+k); result = read(ef / 'result.json')
                assert result['selected'] == chosen and result['openedDataFiles'] == opened['development']
                assert result['modes'] == modes and result['arm'] == arm and result['seed'] == seed
                snapshot = read(ef / 'snapshot.json')
                effective = dict(study, output=study['output']+f'/epoch-{epoch:02d}', fit=dict(study['fit'], epochs=epoch))
                assert snapshot == dict(studyId=study['id'], epoch=epoch, fixedEpochs=epochs, modes=modes, effectivePlan=effective)
                assert read(ef / 'execution.json')['gpuUuid'] is None
                assert sha(ef / 'draws.npz') == result['drawsSha256']
                loss = read(ef / 'development-likelihoods.json')
                assert [r['id'] for r in loss] == [r['id'] for r in index['games'] if r['split'] == 'development']
                assert result['postNll'] == float(np.mean([r['values']['post'] for r in loss if r['values']['post'] is not None]))
                times = [r['seconds'] for r in result['latency']]
                assert len(times) == study['evaluation']['latencyContexts'] * study['evaluation']['latencyRepeats']
                assert min(times) > 0 and float(np.percentile(times, 95)) == result['latencyP95Seconds']
                audit = remote['models'][k]
                assert audit['postNll'] == result['postNll'] and audit['samples']['contexts'] == result['sampledContexts']
                assert audit['samples']['invalidInventories'] == result['invalidInventories']
                if arm != 'raw': assert result['invalidInventories'] == 0
                draws = read(ef / 'development-samples.json')
                summaries[k] = {f: result[f] for f in ('postNll', 'latencyP95Seconds', 'sampledContexts', 'invalidInventories')}
                summaries[k]['brier'] = {f: float(np.mean([r['values'][f] for r in draws if r['values'][f] is not None]))
                    for f in ('all', 'occupied', 'early', 'late')}
    spec = study['evaluation']; short, long = epochs; decisions = {}
    def path(a, s, e, suffix): return folder / ('evaluate-'+name(a, s, e)) / suffix
    for seed in seeds:
        nll = comparison(read(path('budget', seed, long, 'development-likelihoods.json')),
                         read(path('budget', seed, short, 'development-likelihoods.json')),
                         'post', spec['bootstrapSeed'], spec['bootstrapDraws'])
        expected = remote['comparisons'][str(seed)]; agrees(nll, expected['nll'])
        relative = nll['gain'] / summaries[name('budget', seed, short)]['postNll']
        assert abs(relative - expected['relativeNllImprovement']) < 1e-12
        brier = {}
        for arm, epoch in (('budget', short), ('raw', short), ('raw', long)):
            control = name(arm, seed, epoch); brier[control] = {}
            for field in ('all', 'occupied', 'early', 'late'):
                value = comparison(read(path('budget', seed, long, 'development-samples.json')),
                    read(path(arm, seed, epoch, 'development-samples.json')), field, spec['bootstrapSeed'], spec['bootstrapDraws'])
                agrees(value, expected['brier'][control][field]); brier[control][field] = value
        raw_gain = comparison(read(path('raw', seed, long, 'development-likelihoods.json')),
                              read(path('raw', seed, short, 'development-likelihoods.json')),
                              'post', spec['bootstrapSeed'], spec['bootstrapDraws'])
        agrees(raw_gain, expected['rawTrainingBudgetNllDiagnostic'])
        gates = dict(likelihood=relative >= spec['minimumRelativeNllImprovement'], interval=nll['interval95'][0] > 0,
            calibration=all(x[f]['gain'] >= 0 for x in brier.values() for f in ('all', 'occupied')),
            latency=summaries[name('budget', seed, long)]['latencyP95Seconds'] <= spec['maximumCpuP95Seconds'])
        assert gates == expected['gates'] and all(gates.values()) == expected['passed']
        decisions[str(seed)] = dict(passed=all(gates.values()), gates=gates, relativeNllImprovement=relative,
                                   nll=nll, brier=brier, rawTrainingBudgetNllDiagnostic=raw_gain)
    passed = all(x['passed'] for x in decisions.values())
    assert passed == remote['developmentGatePassed'] == terminal['developmentGatePassed']
    for path_, digest in artifacts.items(): assert sha(ROOT / path_) == digest, path_
    return dict(integrityPassed=True, developmentGatePassed=passed, comparisons=decisions, models=summaries,
        localInputPins=len(study['hashes']), remoteInputPins=len(study['remoteHashes']), closedArtifactPins=artifacts,
        workerExecutions=len(executions), originalTrainingOnly=True, frozenFamilySplitPassed=True,
        fixedSnapshotSelectionPassed=True, bootstrapAndGateArithmeticPassed=True, supervisorVerifiedAbsent=True,
        developmentOnly=True, freshGeneralizationEvidence=False, strengthEvidence=False, automaticGames=False, defaultChanged=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); a = p.parse_args()
    plan = read(a.plan); output = ROOT / plan['output']; output.mkdir(exist_ok=False); start = time.monotonic()
    def timeout(*_): raise TimeoutError('Closed optimization archive review wall limit')
    signal.signal(signal.SIGALRM, timeout); signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name_, digest in plan['hashes'].items(): assert sha(ROOT / name_) == digest, name_
            import json
            (output / 'protocol.json').write_text(json.dumps(plan, indent=2)+'\n')
            result = review(plan); result.update(checkedAt=datetime.now(timezone.utc).isoformat(), seconds=time.monotonic()-start)
            for name_, digest in plan['hashes'].items(): assert sha(ROOT / name_) == digest, name_
            (output / 'review.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
            print(json.dumps({k:v for k,v in result.items() if k != 'closedArtifactPins'}, indent=2))
    except BaseException as error:
        import json
        (output / 'failure.json').write_text(json.dumps(dict(error=repr(error), traceback=traceback.format_exc()), indent=2)+'\n')
        raise
    finally: signal.alarm(0)
