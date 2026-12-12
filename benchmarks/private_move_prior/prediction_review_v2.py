"""Independent NumPy-only review of saved predictions; never fits a model.

Rebuild labels/action ordering from the qualified export, metrics from the
probability arrays, and grouped uncertainty from paired game losses. Neither
the training module nor its metric implementation is imported here.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

SEEDS = (83910001, 83910002)


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def within(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Evidence path escapes its registered root')
    return path


def close(actual, expected):
    if isinstance(expected, dict):
        assert set(actual) == set(expected)
        for key in expected:
            close(actual[key], expected[key])
    elif isinstance(expected, list):
        assert len(actual) == len(expected)
        for a, b in zip(actual, expected, strict=True):
            close(a, b)
    elif isinstance(expected, float):
        assert np.isfinite(actual) and abs(actual - expected) <= 1e-9
    else:
        assert actual == expected


def point(probabilities, label):
    p = np.asarray(probabilities, dtype=np.float64)
    assert p.ndim == 1 and 0 <= label < len(p)
    assert np.isfinite(p).all() and np.min(p) > 0 and abs(p.sum() - 1) <= 2e-6
    ties = np.count_nonzero(p == p[label]); larger = np.count_nonzero(p > p[label])
    def credit(k):
        return float(max(0, min(ties, min(k, len(p)) - larger)) / ties)
    residual = p.copy(); residual[label] -= 1
    best = p == np.max(p)
    return dict(loss=float(-np.log(p[label])), top1=credit(1), top5=credit(5),
        brier=float(np.dot(residual, residual)), confidence=float(np.max(p)),
        correct=float(best[label] / np.count_nonzero(best)))


def aggregate(rows):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r['game']].append(r)
    assert grouped
    totals = {k: 0. for k in ('loss', 'brier', 'top1', 'top5')}; calibration = np.zeros(10)
    for game in grouped.values():
        for r in game:
            for k in totals:
                totals[k] += r[k] / (len(game) * len(grouped))
            calibration[min(int(r['confidence'] * 10), 9)] += (r['confidence'] - r['correct']) / (len(game) * len(grouped))
    return dict(games=len(grouped), decisions=len(rows), groups=len({r['group'] for r in rows}),
        **totals, top1Ece10=float(np.abs(calibration).sum()))


def gain(candidate, baseline):
    differences = defaultdict(lambda: defaultdict(list))
    for a, b in zip(candidate, baseline, strict=True):
        assert all(a[k] == b[k] for k in ('game', 'group', 'decision', 'capture', 'split', 'family'))
        differences[a['group']][a['game']].append(b['loss'] - a['loss'])
    assert len(differences) >= 2
    groups = sorted(differences)
    numerator = np.array([sum(sum(x) / len(x) for x in differences[g].values()) for g in groups])
    denominator = np.array([len(differences[g]) for g in groups])
    draws = np.random.default_rng(83910003).integers(len(groups), size=(10000, len(groups)))
    samples = numerator[draws].sum(axis=1) / denominator[draws].sum(axis=1)
    interval = np.quantile(samples, [.025, .975])
    absolute = float(numerator.sum() / denominator.sum()); base_loss = aggregate(baseline)['loss']
    return dict(absoluteGain=absolute, relativeGain=absolute/base_loss if base_loss else 0.,
        paired95=list(map(float, interval)), groups=len(groups), replicates=10000, seed=83910003)


def evaluate_records(candidate, baselines):
    def slices(row):
        return {'overall', 'capture' if row['capture'] else 'quiet', row['split'],
            row['split'] + ('/capture' if row['capture'] else '/quiet'), 'family/' + row['family']}
    names = {'overall', 'capture', 'quiet', 'test-group', 'test-family',
             'test-group/capture', 'test-group/quiet', 'test-family/capture', 'test-family/quiet'}
    names |= {'family/' + r['family'] for r in candidate}
    result = {}; passed = True
    for name, baseline in baselines.items():
        overall = gain(candidate, baseline)
        passed &= overall['relativeGain'] >= .05 and overall['paired95'][0] > 0
        subsets = {}
        for subset in sorted(names):
            a = aggregate([r for r in candidate if subset in slices(r)])
            b = aggregate([r for r in baseline if subset in slices(r)])
            okay = a['loss'] <= b['loss']; passed &= okay
            subsets[subset] = dict(candidate=a, baseline=b, noRegression=okay)
        result[name] = dict(overall=overall, subsets=subsets)
    return dict(passed=bool(passed), comparisons=result, strengthEvidence=False)


def review(qualified, fitting, evaluation):
    qualified, fitting, evaluation = map(Path, (qualified, fitting, evaluation))
    gate = read(qualified / 'gate.json'); manifest_path = qualified / 'export/dataset.json'
    assert gate['passed'] and gate['contracts']['passed'] and gate['independentReview']['passed']
    assert sha(manifest_path) == gate['datasetSha256']
    manifest = read(manifest_path); membership = defaultdict(set)
    for game in manifest['records']:
        membership[game['group']].add(game['split'])
    assert all(len(splits) == 1 for splits in membership.values())
    selection = read(evaluation / 'selection.json'); report = read(evaluation / 'result.json')
    assert [r['seed'] for r in selection] == list(SEEDS)
    assert [r['seed'] for r in report['seeds']] == list(SEEDS)
    assert report['datasetSha256'] == gate['datasetSha256']
    assert report['offlineValidityPassed'] is False and report['automaticGames'] is False
    checks = []
    for selected, stated in zip(selection, report['seeds'], strict=True):
        seed = selected['seed']; folder = fitting / str(seed); receipt_path = folder / 'receipt.json'
        receipt = read(receipt_path)
        assert sha(receipt_path) == selected['receiptSha256']
        assert receipt['completed'] and receipt['seed'] == seed
        assert receipt['datasetSha256'] == gate['datasetSha256']
        assert receipt['openedSplits'] == ['train', 'validation'] and receipt['testPredictions'] == 0
        expected_opened = []
        for split in ('train', 'validation'):
            count = 0
            for game in manifest['records']:
                if game['split'] != split:
                    continue
                directory = within(qualified / 'export', game['directory'])
                assert sha(directory / 'record.json') == game['recordSha256']
                expected_opened.extend(str(within(directory, role['file']))
                    for role in read(directory / 'record.json')['roles'])
                count += game['decisions']
            assert receipt['trainingDecisions' if split == 'train' else 'validationDecisions'] == count
        assert receipt['openedFiles'] == expected_opened
        assert [r['epoch'] for r in receipt['epochs']] == list(range(1, 11))
        for epoch in receipt['epochs']:
            assert sha(within(folder, epoch['checkpoint'])) == epoch['sha256']
        best = min(receipt['epochs'], key=lambda r: (r['validationLoss'], r['epoch']))
        assert best == receipt['selected'] and best['epoch'] == selected['epoch'] == stated['epoch']
        assert best['sha256'] == selected['checkpointSha256'] == stated['checkpointSha256']
        assert within(folder, best['checkpoint']) == Path(selected['path']).resolve()
        path = evaluation / f'{seed}-predictions.npz'; records_path = evaluation / f'{seed}-records.json'
        assert sha(path) == stated['predictionsSha256'] and sha(records_path) == stated['recordsSha256']
        recorded = read(records_path); rebuilt = {k: [] for k in ('candidate', 'native', 'uniform')}
        opened = []; index = 0
        with np.load(path, allow_pickle=False) as compressed_predictions:
            # NPZ lookup decompresses a member on every access. Cache each
            # immutable array once; all validation/math below stays identical.
            predictions = {key: compressed_predictions[key] for key in compressed_predictions.files}
            offsets = predictions['offsets']; assert offsets[0] == 0 and np.all(np.diff(offsets) > 0)
            assert offsets[-1] == len(predictions['probabilities']) == len(predictions['native']) == len(predictions['actions'])
            for game in manifest['records']:
                if game['split'] not in ('test-group', 'test-family'):
                    continue
                directory = within(qualified / 'export', game['directory'])
                assert sha(directory / 'record.json') == game['recordSha256']
                record = read(directory / 'record.json'); decision = 0
                for role in record['roles']:
                    arrays_path = within(directory, role['file']); assert sha(arrays_path) == role['sha256']
                    opened.append(str(arrays_path))
                    with np.load(arrays_path, allow_pickle=False) as compressed_source:
                        source = {key: compressed_source[key] for key in compressed_source.files}
                        for j, label in enumerate(source['labels']):
                            mask = source['mask'][j]; n = int(mask.sum())
                            assert mask[:n].all() and not mask[n:].any()
                            start, end = offsets[index:index+2]; assert end-start == n
                            assert label == predictions['labels'][index] and 0 <= label < n
                            assert np.array_equal(source['actions'][j, :n], predictions['actions'][start:end])
                            assert np.array_equal(source['baseline'][j, :n], predictions['native'][start:end])
                            p = predictions['probabilities'][start:end]
                            assert np.min(p) >= .2/n - 1e-7
                            meta = dict(game=game['id'], group=game['group'], split=game['split'],
                                family=game['family'], decision=decision, capture=bool(source['captures'][j]))
                            for name, probs in [('candidate', p), ('native', source['baseline'][j, :n]),
                                                ('uniform', np.ones(n)/n)]:
                                rebuilt[name].append(dict(meta, **point(probs, int(label))))
                            index += 1; decision += 1
                assert decision == game['decisions']
            assert index == len(offsets)-1 == len(predictions['labels'])
        close(recorded, rebuilt)
        computed = evaluate_records(rebuilt['candidate'], {k: rebuilt[k] for k in ('uniform', 'native')})
        close({k: stated[k] for k in computed}, computed)
        assert opened == report['openedFiles']
        checks.append(dict(seed=seed, decisions=index, predictionGate=computed['passed'],
            predictionsSha256=sha(path), selectionVerified=True, labelsAndActionsVerified=True,
            uniformFloorVerified=True, independentMetricsMatched=True))
    assert report['predictionPassed'] == all(r['predictionGate'] for r in checks)
    return dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(), seeds=checks,
        predictionPassed=report['predictionPassed'], syntheticOnly=bool(gate.get('syntheticOnly')),
        historicalFittingPerformed=False, sourceSha256=sha(__file__),
        evaluationReportSha256=sha(evaluation / 'result.json'), latencyChecked=False,
        offlineValidityPassed=False, strengthEvidence=False, automaticGames=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--qualified', type=Path, required=True)
    p.add_argument('--fitting', type=Path, required=True); p.add_argument('--evaluation', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); args = p.parse_args()
    result = review(args.qualified, args.fitting, args.evaluation)
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2); stream.write('\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
