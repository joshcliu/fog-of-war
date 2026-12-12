"""Local closed-study audit of fetched provenance, selection and gate arithmetic.

The remote independent reviewer replays every likelihood and saved proposal.
This second boundary audit checks the downloaded identities and reproduces
family-bootstrap comparisons from the saved per-game observations. It never
fits a model, chooses a checkpoint or changes a gate.
"""
import argparse
from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def comparison(a, b, field, seed, draws):
    assert [(r['id'], r['group']) for r in a] == [(r['id'], r['group']) for r in b]
    groups = OrderedDict()
    for left, right in zip(a, b):
        x, y = left['values'][field], right['values'][field]
        if x is None or y is None:
            assert x is None and y is None
            continue
        assert np.isfinite([x, y]).all()
        groups.setdefault(left['group'], []).append(y-x)
    values = list(groups.values())
    numerator = np.array([sum(v) for v in values])
    denominator = np.array([len(v) for v in values])
    chosen = np.random.default_rng(seed).integers(len(values), size=(draws, len(values)))
    # Count how often each family appears, separately from the remote review's
    # gather-and-sum calculation. Unequal family sizes remain represented.
    repeated = np.zeros(draws)
    for i, sample in enumerate(chosen):
        counts = np.bincount(sample, minlength=len(values))
        repeated[i] = np.dot(counts, numerator) / np.dot(counts, denominator)
    return dict(gain=float(numerator.sum()/denominator.sum()),
                interval95=np.quantile(repeated, [.025, .975]).tolist(),
                groups=len(values), games=int(denominator.sum()), draws=draws)


def agrees(actual, expected):
    assert actual.keys() == expected.keys()
    for key in actual:
        assert np.allclose(actual[key], expected[key], rtol=1e-12, atol=1e-12), key


def review(plan):
    study = read(ROOT/plan['studyProtocol'])
    folder = ROOT/study['output']
    observation = read(ROOT/plan['closedStatus'])
    assert observation['processPresent'] is False
    assert observation['state']['id'] == study['id']
    terminal = read(folder/'terminal.json')
    assert terminal == observation['terminal'] and not terminal['failed'] and terminal['provenancePassed']
    assert terminal['trainingAdmitted'] and terminal['realGameModelTrained']
    assert not terminal['strengthEvidence'] and not terminal['automaticGames'] and not terminal['defaultChanged']
    assert read(folder/'protocol.json') == study
    pins = {**study['hashes'], **study['remoteHashes']}
    assert read(folder/'inputs-before.json') == read(folder/'inputs-after.json') == pins
    for name, expected in study['hashes'].items():
        assert sha(ROOT/name) == expected, name
    artifact_pins = {str(p.relative_to(ROOT)):sha(p) for p in folder.rglob('*') if p.is_file()}
    index = read(folder/'data-index.json')
    assert index['admitted'] and index['privateExportPassed'] and index['labelsAfterPrivateExport']
    partitions = {s: {r['group'] for r in index['games'] if r['split'] == s}
                  for s in ('train', 'validation', 'test')}
    assert not (partitions['train'] & partitions['validation'] or partitions['train'] & partitions['test'] or partitions['validation'] & partitions['test'])
    for row in index['games'] + index['excluded']:
        for stream in row['streams']:
            assert sha(ROOT/stream['path']) == stream['sha256'], stream['path']
    opened = {split: {s['path']:s['sha256'] for r in index['games'] if r['split'] in splits for s in r['streams']}
              for split, splits in (('fit', {'train', 'validation'}), ('test', {'test'}))}
    selected = read(folder/'selected-before-test.json')
    remote = read(folder/'review/result.json')
    assert remote['integrityPassed']
    executions = []
    for path in folder.glob('*/execution.json'):
        execution = read(path)
        assert execution['ok'] and execution['returncode'] == 0 and execution['error'] is None, path
        assert execution['peakRssBytes'] <= study['resources']['workerRssGiB']*1024**3
        executions.append(str(path.relative_to(ROOT)))
    assert len(executions) == 64+4+6+1+1  # Exports, fits, evaluations, review, CPU contracts.
    summaries = {}
    for seed in study['fit']['seeds']:
        for arm in ('raw_train', 'inventory_train'):
            key = f'{arm}-{seed}'
            fit = read(folder/key/'result.json')
            assert fit['testFilesOpened'] == 0 and fit['openedDataFiles'] == opened['fit']
            assert len(fit['epochs']) == study['fit']['epochs']
            for epoch in fit['epochs']:
                assert sha(ROOT/epoch['checkpoint']) == epoch['sha256']
                assert sha(ROOT/epoch['validationPath']) == epoch['validationSha256']
            chosen = min(fit['epochs'], key=lambda r:(r['validationPostNll'],r['epoch']))
            assert chosen == selected[key] == fit['selected']
            for decoder in (('raw', 'inventory') if arm == 'raw_train' else ('inventory',)):
                name = f'{key}-{decoder}'
                p = folder/('evaluate-'+name)
                result = read(p/'result.json')
                assert result['selected'] == chosen and result['openedDataFiles'] == opened['test']
                assert sha(p/'draws.npz') == result['drawsSha256']
                losses = read(p/'test-likelihoods.json')
                expected_nll = float(np.mean([r['values']['post'] for r in losses if r['values']['post'] is not None]))
                assert expected_nll == result['postNll']
                timings = [r['seconds'] for r in result['latency']]
                assert len(timings) == 96 and min(timings) > 0
                assert float(np.percentile(timings,95)) == result['latencyP95Seconds']
                audit = remote['modelReviews'][name]
                assert audit['postNll'] == result['postNll'] and audit['sampleAudit']['contexts'] == result['sampledContexts']
                assert audit['sampleAudit']['invalidInventories'] == result['invalidInventories']
                if decoder == 'inventory':
                    assert result['invalidInventories'] == 0
                summaries[name] = {k:result[k] for k in ('postNll','latencyP95Seconds','sampledContexts','invalidInventories','meanUniquePlacements')}
    spec = study['evaluation']
    decisions = {}
    for seed in study['fit']['seeds']:
        ca = folder/f'evaluate-inventory_train-{seed}-inventory'
        cb = folder/f'evaluate-raw_train-{seed}-inventory'
        nll = comparison(read(ca/'test-likelihoods.json'), read(cb/'test-likelihoods.json'),
                         'post', spec['bootstrapSeed'], spec['bootstrapDraws'])
        expected = remote['comparisons'][str(seed)]
        agrees(nll, expected['nll'])
        relative = nll['gain']/summaries[f'raw_train-{seed}-inventory']['postNll']
        assert abs(relative-expected['relativeNllImprovement']) < 1e-12
        brier = {}
        for decoder in ('inventory','raw'):
            control = folder/f'evaluate-raw_train-{seed}-{decoder}'
            brier[decoder] = {}
            for field in ('all','occupied'):
                value = comparison(read(ca/'test-samples.json'), read(control/'test-samples.json'),
                                   field, spec['bootstrapSeed'], spec['bootstrapDraws'])
                agrees(value, expected['sampledBrier'][decoder][field])
                brier[decoder][field] = value
        gates = dict(relativeNll=relative>=spec['minimumRelativeNllImprovement'],
                     nllInterval=nll['interval95'][0]>0,
                     latency=summaries[f'inventory_train-{seed}-inventory']['latencyP95Seconds']<=spec['maximumCpuP95Seconds'],
                     brier=all(r['gain']>=0 for d in brier.values() for r in d.values()))
        assert all(gates.values()) == expected['passed']
        decisions[str(seed)] = dict(passed=all(gates.values()), gates=gates,
                                   relativeNllImprovement=relative,nll=nll,brier=brier)
    passed = all(r['passed'] for r in decisions.values())
    assert passed == remote['scientificGatePassed'] == terminal['scientificGatePassed']
    for path, expected in artifact_pins.items():
        assert sha(ROOT/path) == expected, path
    return dict(integrityPassed=True,scientificGatePassed=passed,comparisons=decisions,models=summaries,
        localInputPins=len(study['hashes']),remoteInputPins=len(study['remoteHashes']),
        closedArtifactPins=artifact_pins,workerExecutions=len(executions),
        sourcePinsBeforeAfterPassed=True,sealedSelectionPassed=True,bootstrapAndGateArithmeticPassed=True,
        allExportedDataHashesPassed=True,supervisorVerifiedAbsent=True,
        predictionOnly=True,strengthEvidence=False,automaticGames=False,defaultChanged=False)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=read(args.plan)
    output=ROOT/plan['output'];output.mkdir(exist_ok=False)
    started=time.monotonic()
    with compute_slot(plan['id']):
        for path, expected in plan['hashes'].items():
            assert sha(ROOT/path)==expected,path
        (output/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
        result=review(plan)
        result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started)
        for path, expected in plan['hashes'].items():
            assert sha(ROOT/path)==expected,path
        (output/'review.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:v for k,v in result.items() if k!='closedArtifactPins'},indent=2))
