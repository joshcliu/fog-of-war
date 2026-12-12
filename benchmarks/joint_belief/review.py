"""Independent selected-weight replay and paired family-level assessment."""
import argparse
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.learning_data import ARMS, load_games, read, save, sha
from research.selfplay.joint_belief import Constraints, JointBelief


@torch.no_grad()
def independent_replay(model, games, expected, conditioned):
    by_id = {x['id']: x for x in expected}
    assert set(by_id) == {g['id'] for g in games}
    maximum = 0.
    decisions = 0
    for game in games:
        reference = by_id[game['id']]
        assert reference['group'] == game['group']
        for stream, observed in zip(game['streams'], reference['streams']):
            assert observed['side'] == stream['side']
            f = torch.tensor(stream['features'], dtype=torch.float32)[:, None]
            h, z = model.sequence(f)
            times = torch.tensor(stream['decisions'])
            # Reconstruct constraints from private facts instead of trusting
            # exported training masks or the fit's batched gather indices.
            constraints = Constraints.from_private(f[times, 0], stream['enemy_totals'][times])
            target = torch.tensor(stream['targets'])
            size = (f[times, 0, 12] == 0).sum((1, 2))
            nll = -model.log_prob(h[times, 0], z[times, 0], target, constraints, conditioned=conditioned) / size.clamp_min(1)
            assert times.tolist() == observed['times']
            assert (size > 0).tolist() == observed['valid']
            error = float(np.max(np.abs(nll.numpy() - np.asarray(observed['nll']))))
            assert error < 2e-4, (game['id'], stream['side'], error)
            maximum = max(maximum, error)
            decisions += len(times)
        for phase, lower in (('all', 0), ('post', 24), ('late', 80)):
            means = []
            for stream in reference['streams']:
                x = [v for t, v, k in zip(stream['times'], stream['nll'], stream['valid']) if k and t >= lower]
                if x:
                    means.append(np.mean(x))
            want = float(np.mean(means)) if means else None
            assert want == reference['values'][phase]
    return dict(games=len(games), decisions=decisions, maximumAbsoluteDifference=maximum)


def bootstrap(rows, candidate, control, seed, draws):
    grouped = defaultdict(list)
    for row, a, b in zip(rows, candidate, control):
        if a is not None and b is not None:
            grouped[row['group']].append(float(b) - float(a))
        else:
            assert a is None and b is None
    values = list(grouped.values())
    if not values:
        raise ValueError('No paired eligible families')
    sums = np.asarray([sum(v) for v in values])
    counts = np.asarray([len(v) for v in values])
    rng = np.random.default_rng(seed)
    selections = rng.integers(len(values), size=(draws, len(values)))
    samples = sums[selections].sum(1) / counts[selections].sum(1)
    return dict(gain=float(sums.sum()/counts.sum()), interval95=np.quantile(samples, [.025, .975]).tolist(),
                groups=len(values), games=int(counts.sum()), draws=draws)


def assess(plan, out):
    setup()
    folder = ROOT / plan['output']
    selected = read(folder / 'selected-before-test.json')
    validation, _ = load_games(folder, {'validation'})
    test, _ = load_games(folder, {'test'})
    summaries = {}
    pins = {}
    index = read(folder / 'data-index.json')
    permitted = {s['path']: s['sha256'] for g in index['games'] if g['split'] in ('train', 'validation') for s in g['streams']}
    for seed in plan['fit']['seeds']:
        states = []
        for arm in ARMS:
            key = f'{arm}-{seed}'
            fit = read(folder / key / 'result.json')
            assert fit['testFilesOpened'] == 0 and len(fit['epochs']) == plan['fit']['epochs']
            assert fit['openedDataFiles'] == permitted
            choices = []
            for epoch in fit['epochs']:
                for name, digest in ((epoch['checkpoint'], epoch['sha256']),
                                     (epoch['validationPath'], epoch['validationSha256'])):
                    assert sha(ROOT / name) == digest
                    pins[name] = digest
                prediction = read(ROOT / epoch['validationPath'])
                value = float(np.mean([r['values']['post'] for r in prediction if r['values']['post'] is not None]))
                assert value == epoch['validationPostNll']
                choices.append((value, epoch['epoch'], epoch))
            chosen = min(choices, key=lambda x: x[:2])[2]
            assert chosen == fit['selected'] == selected[key]
            assert sha(folder / key / 'initial.pt') == fit['initialSha256']
            states.append(torch.load(folder / key / 'initial.pt', map_location='cpu', weights_only=True))
            model = JointBelief().eval()
            weights = torch.load(ROOT / chosen['checkpoint'], map_location='cpu', weights_only=True)
            model.load_state_dict(weights['state'])
            validation_review = independent_replay(model, validation, read(ROOT / chosen['validationPath']), arm == 'joint')
            predictions = read(folder / ('evaluate-' + key) / 'test-likelihoods.json')
            test_review = independent_replay(model, test, predictions, arm == 'joint')
            samples = read(folder / ('evaluate-' + key) / 'test-samples.json')
            assert [r['id'] for r in samples] == [r['id'] for r in predictions]
            # Recompute all Brier summaries from the saved integer histograms.
            for game, sample in zip(test, samples):
                for stream, saved in zip(game['streams'], sample['streams']):
                    for example in saved['examples']:
                        index = example['index']
                        ply = int(stream['decisions'][index])
                        assert ply == example['ply'] and example['currentObservationPassed']
                        histogram = np.asarray(example['histogram'])
                        assert histogram.shape == (64, 7) and (histogram >= 0).all() and (histogram.sum(1) == 64).all()
                        target = stream['targets'][index]
                        hidden = ~stream['features'][ply, 12].reshape(64)
                        probs = histogram / 64
                        error = ((probs - np.eye(7)[target])**2).sum(1)
                        for field, mask in (('all', hidden), ('occupied', hidden & (target > 0))):
                            want = float(error[mask].mean()) if mask.any() else None
                            assert want == example['values'][field]
                for field in ('all', 'occupied', 'recent', 'kingProbability'):
                    means = []
                    for stream in sample['streams']:
                        x = [v['values'][field] for v in stream['examples'] if v['values'][field] is not None]
                        if x:
                            means.append(float(np.mean(x)))
                    assert sample['values'][field] == (float(np.mean(means)) if means else None)
            summary = read(folder / ('evaluate-' + key) / 'result.json')
            summaries[key] = dict(validationReplay=validation_review, testReplay=test_review,
                                  postNll=summary['postNll'], latencyP95Seconds=summary['latencyP95Seconds'])
            save(out / (key + '-audit.json'), summaries[key])
        assert states[0].keys() == states[1].keys()
        assert all(torch.equal(states[0][k], states[1][k]) for k in states[0])
    comparisons = {}
    spec = plan['evaluation']
    for seed in plan['fit']['seeds']:
        candidate = read(folder / f'evaluate-joint-{seed}' / 'test-likelihoods.json')
        control = read(folder / f'evaluate-inventory_control-{seed}' / 'test-likelihoods.json')
        a = [r['values']['post'] for r in candidate]
        b = [r['values']['post'] for r in control]
        gain = bootstrap(candidate, a, b, spec['bootstrapSeed'], spec['bootstrapDraws'])
        relative = gain['gain'] / float(np.mean([x for x in b if x is not None]))
        ca = read(folder / f'evaluate-joint-{seed}' / 'test-samples.json')
        cb = read(folder / f'evaluate-inventory_control-{seed}' / 'test-samples.json')
        brier = {field: bootstrap(ca, [r['values'][field] for r in ca], [r['values'][field] for r in cb],
                                   spec['bootstrapSeed'], spec['bootstrapDraws']) for field in ('all', 'occupied')}
        fast = summaries[f'joint-{seed}']['latencyP95Seconds'] <= spec['maximumCpuP95Seconds']
        passed = relative >= spec['minimumRelativeNllImprovement'] and gain['interval95'][0] > 0 and fast and all(x['gain'] >= 0 for x in brier.values())
        comparisons[str(seed)] = dict(passed=passed, nll=gain, relativeNllImprovement=relative,
                                      sampledBrier=brier, latencyPassed=fast)
    save(out / 'result.json', dict(integrityPassed=True, scientificGatePassed=all(x['passed'] for x in comparisons.values()),
        comparisons=comparisons, modelReviews=summaries, checkpointPins=pins, realGameModelTrained=True,
        strengthEvidence=False, automaticGames=False, defaultChanged=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assess(read(args.plan), args.output)
