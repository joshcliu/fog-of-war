"""Fixed training-budget snapshots; no validation-based checkpoint selection."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.spatial_data import load_games, make_model, modes, read, save, sha
from benchmarks.inventory_learning.spatial_evaluate import evaluate as evaluate_model
from benchmarks.inventory_learning.budget_review import likelihood, extra_sample_metrics
from benchmarks.inventory_learning.review import samples
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.review import bootstrap

ARMS = ('raw', 'budget')


def validate(plan):
    epochs = plan['snapshotEpochs']
    assert len(epochs) == 2 and epochs == sorted(set(epochs)) and epochs[0] > 0
    assert epochs[-1] == plan['fit']['epochs']
    assert list(plan['arms']) == list(ARMS)
    assert len(set(plan['fit']['seeds'])) == len(plan['fit']['seeds'])


def key(arm, seed, epoch):
    assert arm in ARMS
    return f'{arm}-{seed}-e{epoch:02d}'


def snapshot_plan(plan, epoch):
    validate(plan)
    assert epoch in plan['snapshotEpochs']
    return dict(plan, output=plan['output'] + f'/epoch-{epoch:02d}',
                fit=dict(plan['fit'], epochs=epoch))


def seal(plan):
    validate(plan); folder = ROOT / plan['output']; sealed = {}
    for epoch in plan['snapshotEpochs']:
        subset = {}
        for seed in plan['fit']['seeds']:
            for arm in ARMS:
                name = f'{arm}-{seed}'; fit = read(folder / name / 'result.json')
                assert fit['selectionRule'] == 'fixed-final-epoch'
                assert [x['epoch'] for x in fit['epochs']] == list(range(1, plan['fit']['epochs'] + 1))
                assert fit['selected'] == fit['epochs'][-1] and fit['modes'] == modes(arm)
                assert fit['developmentFilesOpened'] == 0
                for row in fit['epochs']:
                    assert sha(ROOT / row['checkpoint']) == row['sha256']
                chosen = fit['epochs'][epoch - 1]
                subset[name] = chosen
                sealed[key(arm, seed, epoch)] = chosen
        subfolder = ROOT / snapshot_plan(plan, epoch)['output']
        subfolder.mkdir(exist_ok=False)
        save(subfolder / 'sealed-models.json', subset)
    save(folder / 'sealed-models.json', sealed)
    return sealed


def evaluate(plan, arm, seed, epoch, output):
    validate(plan); assert arm in ARMS and seed in plan['fit']['seeds']
    derived = snapshot_plan(plan, epoch)
    evaluate_model(derived, arm, seed, output)
    result = read(output / 'result.json')
    assert result['selected'] == read(ROOT / plan['output'] / 'sealed-models.json')[key(arm, seed, epoch)]
    save(output / 'snapshot.json', dict(studyId=plan['id'], epoch=epoch,
         fixedEpochs=plan['snapshotEpochs'], modes=modes(arm), effectivePlan=derived))


def assess(plan, output):
    validate(plan); setup(); folder = ROOT / plan['output']
    index = read(ROOT / plan['dataIndex']); dev, dev_pins = load_games(plan, 'development')
    fit_pins = {s['path']: s['sha256'] for r in index['games'] if r['split'] == 'fit' for s in r['streams']}
    sealed = read(folder / 'sealed-models.json'); models = {}; initial_parity = []
    for seed in plan['fit']['seeds']:
        initials = []
        for arm in ARMS:
            fit_dir = folder / f'{arm}-{seed}'; fit = read(fit_dir / 'result.json')
            assert fit['openedDataFiles'] == fit_pins and fit['developmentFilesOpened'] == 0
            assert fit['selectionRule'] == 'fixed-final-epoch' and fit['modes'] == modes(arm)
            assert [e['epoch'] for e in fit['epochs']] == list(range(1, plan['fit']['epochs'] + 1))
            assert fit['selected'] == fit['epochs'][-1]
            for row in fit['epochs']:
                assert sha(ROOT / row['checkpoint']) == row['sha256']
            assert sha(fit_dir / 'initial.pt') == fit['initialSha256']
            initials.append(torch.load(fit_dir / 'initial.pt', map_location='cpu', weights_only=True))
            for epoch in plan['snapshotEpochs']:
                name = key(arm, seed, epoch); chosen = sealed[name]
                assert chosen == fit['epochs'][epoch - 1]
                subset = read(ROOT / snapshot_plan(plan, epoch)['output'] / 'sealed-models.json')
                assert subset[f'{arm}-{seed}'] == chosen
                checkpoint = torch.load(ROOT / chosen['checkpoint'], map_location='cpu', weights_only=True)
                assert (checkpoint['arm'], checkpoint['seed'], checkpoint['epoch']) == (arm, seed, epoch)
                assert checkpoint['modes'] == modes(arm)
                model = make_model(arm).eval(); model.load_state_dict(checkpoint['state'])
                ef = folder / ('evaluate-' + name); result = read(ef / 'result.json')
                assert result['selected'] == chosen and result['openedDataFiles'] == dev_pins
                assert result['modes'] == modes(arm)
                snapshot = read(ef / 'snapshot.json')
                assert snapshot == dict(studyId=plan['id'], epoch=epoch, fixedEpochs=plan['snapshotEpochs'],
                                        modes=modes(arm), effectivePlan=snapshot_plan(plan, epoch))
                expected = read(ef / 'development-likelihoods.json'); draws = read(ef / 'development-samples.json')
                a = likelihood(model, dev, expected, arm)
                b = samples(dev, draws, ef, 'raw' if arm == 'raw' else 'inventory')
                extra_sample_metrics(dev, draws)
                assert result['postNll'] == float(np.mean([r['values']['post'] for r in expected if r['values']['post'] is not None]))
                assert len(result['latency']) == plan['evaluation']['latencyContexts'] * plan['evaluation']['latencyRepeats']
                assert result['latencyP95Seconds'] == float(np.percentile([r['seconds'] for r in result['latency']], 95))
                models[name] = dict(likelihood=a, samples=b, postNll=result['postNll'],
                                    latencyP95Seconds=result['latencyP95Seconds'])
                save(output / (name + '.json'), models[name])
        assert initials[0].keys() == initials[1].keys()
        assert all(torch.equal(initials[0][k], initials[1][k]) for k in initials[0])
        initial_parity.append(seed)
    expected_keys = {key(a, s, e) for a in ARMS for s in plan['fit']['seeds'] for e in plan['snapshotEpochs']}
    assert set(models) == set(sealed) == expected_keys
    spec = plan['evaluation']; short, long = plan['snapshotEpochs']; comparisons = {}
    for seed in plan['fit']['seeds']:
        name = key('budget', seed, long); cf = folder / ('evaluate-' + name)
        baseline = folder / ('evaluate-' + key('budget', seed, short))
        def compare(left, right, field):
            assert [(r['id'], r['group']) for r in left] == [(r['id'], r['group']) for r in right]
            return bootstrap(left, [r['values'][field] for r in left], [r['values'][field] for r in right],
                             spec['bootstrapSeed'], spec['bootstrapDraws'])
        nll = compare(read(cf / 'development-likelihoods.json'), read(baseline / 'development-likelihoods.json'), 'post')
        relative = nll['gain'] / models[key('budget', seed, short)]['postNll']
        candidate = read(cf / 'development-samples.json'); brier = {}
        for arm, epoch in (('budget', short), ('raw', short), ('raw', long)):
            control = key(arm, seed, epoch)
            rows = read(folder / ('evaluate-' + control) / 'development-samples.json')
            brier[control] = {f: compare(candidate, rows, f) for f in ('all', 'occupied', 'early', 'late')}
        raw_gain = compare(read(folder / ('evaluate-' + key('raw', seed, long)) / 'development-likelihoods.json'),
                           read(folder / ('evaluate-' + key('raw', seed, short)) / 'development-likelihoods.json'), 'post')
        gates = dict(likelihood=relative >= spec['minimumRelativeNllImprovement'], interval=nll['interval95'][0] > 0,
            calibration=all(x[f]['gain'] >= 0 for x in brier.values() for f in ('all', 'occupied')),
            latency=models[name]['latencyP95Seconds'] <= spec['maximumCpuP95Seconds'])
        comparisons[str(seed)] = dict(passed=all(gates.values()), gates=gates, nll=nll,
            relativeNllImprovement=relative, brier=brier, rawTrainingBudgetNllDiagnostic=raw_gain)
    save(output / 'result.json', dict(integrityPassed=True, developmentGatePassed=all(x['passed'] for x in comparisons.values()),
        comparisons=comparisons, models=models, pairedInitializations=initial_parity,
        fixedSnapshotEpochs=plan['snapshotEpochs'], developmentOnly=True, freshGeneralizationEvidence=False,
        strengthEvidence=False, automaticGames=False, defaultChanged=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('action', choices=['evaluate', 'review'])
    p.add_argument('--plan', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    p.add_argument('--arm', choices=ARMS); p.add_argument('--seed', type=int); p.add_argument('--epoch', type=int)
    a = p.parse_args(); plan = read(a.plan)
    if a.action == 'evaluate': evaluate(plan, a.arm, a.seed, a.epoch, a.output)
    else: assess(plan, a.output)
