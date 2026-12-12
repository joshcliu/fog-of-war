"""Posthoc learning diagnosis on the closed, already-consumed V2 corpus.

No fitting, model selection, game execution or fresh paired-corpus access.
Selected and final checkpoints are reported regardless of their performance.
"""
from collections import Counter
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.action_value.model import ActionValue, arrays
from benchmarks.action_value.fit import predict
from benchmarks.action_value.audit_evidence import sha


def read(path):
    return json.loads(path.read_text())


def summarize(rows, predictions):
    y = np.array([r['outcomes'] for r in rows], dtype=np.float64)
    assert y.shape == (len(rows), 2, 4) and np.isfinite(y).all()
    p = np.asarray(predictions, dtype=np.float64)
    assert p.shape == (len(rows), 2) and np.isfinite(p).all()
    counts = Counter(r['group'] for r in rows)
    w = np.array([1 / (len(counts) * counts[r['group']]) for r in rows])
    assert abs(w.sum() - 1) < 1e-12
    means = y.mean(2)
    gap = means[:, 1] - means[:, 0]
    estimated_gap = p[:, 1] - p[:, 0]
    gap_error = float(w @ ((estimated_gap - gap) ** 2))
    center_error = float(w @ ((p.mean(1) - means.mean(1)) ** 2))
    means_error = float(w @ ((p - means) ** 2).mean(1))
    assert abs(means_error - (center_error + gap_error / 4)) < 1e-12
    residual = float(w @ ((y - means[:, :, None]) ** 2).mean((1, 2)))
    brier = float(w @ ((p[:, :, None] - y) ** 2).mean((1, 2)))
    assert abs(brier - (means_error + residual)) < 1e-12
    x = estimated_gap - w @ estimated_gap
    z = gap - w @ gap
    denominator = float(np.sqrt((w @ (x * x)) * (w @ (z * z))))
    chosen = np.argmax(p[:, ::-1], axis=1)  # Do not use argmax's reversed tie rule.
    chosen = (p[:, 1] > p[:, 0]).astype(int)
    return dict(parents=len(rows), families=len(counts), brier=brier,
                meanOutcomeMse=means_error, positionCenterMse=center_error,
                actionGapMse=gap_error, zeroGapMse=float(w @ (gap * gap)),
                repeatResidual=residual,
                gapCorrelation=float(w @ (x * z)) / denominator if denominator else None,
                predictedGapRms=float(np.sqrt(w @ (estimated_gap ** 2))),
                observedGapRms=float(np.sqrt(w @ (gap ** 2))),
                alternativeFraction=float(w @ chosen),
                continuationScore=float(w @ means[np.arange(len(rows)), chosen]),
                originalScore=float(w @ means[:, 0]),
                gainOverOriginal=float(w @ (chosen * gap)))


def main():
    method_path = ROOT / 'results/action-value-training-gap-method-2026-11-12-v1.json'
    method = read(method_path)
    out = ROOT / method['output']
    assert not out.exists() and method['posthoc'] and not method['trainingOrSelection']
    source = ROOT / method['source']

    def guard(event, values):
        if event == 'open' and isinstance(values[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(values[0])).resolve()
            assert 'sketch5-paired-advantage-corpus-' not in str(path), 'Fresh corpus access'
            assert 'sketch5-paired-advantage-learning-' not in str(path), 'Fresh learner access'
    sys.addaudithook(guard)
    torch.set_num_threads(1)
    terminal = read(source / 'terminal.json')
    assert not terminal['failed'] and terminal['provenancePassed']
    assert read(source / 'prediction-review.json')['passed']
    plan = read(source / 'protocol.json')
    teacher = ROOT / plan['learning']['teacher']['checkpoint']
    teacher_state = torch.load(teacher, map_location='cpu', weights_only=True)['state']
    files = [method_path, Path(__file__).resolve(), source / 'protocol.json',
             source / 'terminal.json', source / 'prediction-review.json', teacher,
             source / 'test-probabilities.npz',
             ROOT / 'benchmarks/action_value/model.py', ROOT / 'benchmarks/action_value/fit.py']
    rows = {}
    for split in ('train', 'validation', 'test'):
        path = source / f'data/{split}.json'
        rows[split] = read(path)
        files.append(path)
    data = {s: arrays([r['features'] for r in rs]) for s, rs in rows.items()}
    sources = {}
    for arm in ('calibration', 'representation'):
        for seed in plan['learning']['seeds']:
            key = f'{arm}-{seed}'
            fit = read(source / key / 'result.json')
            files.extend([source / key / 'result.json', source / key / 'validation-probabilities.npz'])
            sources[key] = dict(selected=fit['selected'], final=fit['epochs'][-1])
            for entry in sources[key].values():
                path = ROOT / entry['checkpoint']
                assert sha(path) == entry['sha256']
                files.append(path)
    pins = {str(p.relative_to(ROOT)): sha(p) for p in set(files)}
    reports = {}
    with torch.no_grad(), np.load(source / 'test-probabilities.npz') as saved_test:
        for key, entries in sources.items():
            arm, seed_text = key.rsplit('-', 1)
            reports[key] = {}
            for name, entry in entries.items():
                checkpoint = torch.load(ROOT / entry['checkpoint'], map_location='cpu', weights_only=True)
                assert (checkpoint['arm'], checkpoint['seed'], checkpoint['epoch']) == (arm, int(seed_text), entry['epoch'])
                model = ActionValue(arm, teacher_state)
                model.load_state_dict(checkpoint['state'])
                model.eval()
                metrics, discrepancies = {}, {}
                for split, values in data.items():
                    prediction = predict(model, values, 'cpu')
                    metrics[split] = summarize(rows[split], prediction)
                    if split == 'validation':
                        with np.load(source / key / 'validation-probabilities.npz') as recorded:
                            expected = recorded['predictions'][entry['epoch'] - 1]
                        discrepancies[split] = float(np.max(np.abs(prediction - expected)))
                    if split == 'test' and name == 'selected':
                        discrepancies[split] = float(np.max(np.abs(prediction - saved_test[key])))
                assert all(v <= 2e-6 for v in discrepancies.values()), discrepancies
                reports[key][name] = dict(epoch=entry['epoch'], metrics=metrics,
                                          savedPredictionMaxDifference=discrepancies)
    assert all(sha(ROOT / p) == h for p, h in pins.items())
    result = dict(passed=True, posthoc=True, method=str(method_path.relative_to(ROOT)),
                  inputHashes=pins, results=reports, freshCorpusOpened=False,
                  modelsTrained=False, checkpointSelectionChanged=False, strengthEvidence=False)
    with out.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')
    print(json.dumps({k: {s: {m: v['metrics'][s][m] for m in
          ('brier', 'actionGapMse', 'zeroGapMse', 'gapCorrelation', 'gainOverOriginal')}
          for s in rows} for k, variants in reports.items() for v in [variants['selected']]}, indent=2))


if __name__ == '__main__':
    main()
