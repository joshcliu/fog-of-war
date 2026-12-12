#!/usr/bin/env python3
"""Is the board model calibrated in its tail? Predicted against actual chance of being the true board.

For held-out searches from the scan logs, every board (search boards and the weighted scan sample)
gets the model's probability. Boards are grouped by how far their value for us lies below the
median board of the same search, and by predicted probability relative to an even share; the table
compares the probability mass the model puts in each group with how often the true board was there.

  python board_model_calibration.py RUN WEIGHTS(comma-separated, 11)
"""
import collections
import glob
import json
import math
import sys

import numpy as np

sys.path.insert(0, 'src')
from board_model_fit2 import transform  # noqa: E402


def main():
    run = sys.argv[1]
    w = np.array([float(v) for v in sys.argv[2].split(',')])
    mass, hits, n = collections.Counter(), collections.Counter(), 0
    files = sorted(glob.glob(f'{run}/rows/*.boards.jsonl'))
    cases = sorted({p.split('/')[-1].split('.')[0] for p in files})
    held = set(cases[::5])
    for path in files:
        if path.split('/')[-1].split('.')[0] not in held:
            continue
        for line in open(path):
            try:
                s = json.loads(line)
            except json.JSONDecodeError:
                continue
            if 'scan' not in s or not s['x']:
                continue
            roots = transform(s['x'], True)
            scan_rows, truth_scan = s['scan'], s['scanTruth']
            sample = [r for k, r in enumerate(scan_rows) if k != truth_scan]
            parts, weights = [roots], [np.ones(len(roots))]
            if sample:
                parts.append(transform(sample, False))
                weights.append(np.full(len(sample), max(1., s['rest'] / len(sample))))
            truth = s['truth']
            if truth < 0 and truth_scan >= 0:
                parts.append(transform([scan_rows[truth_scan]], False))
                weights.append(np.ones(1))
                truth = sum(len(p) for p in parts) - 1
            if truth < 0:
                continue
            x, wt = np.vstack(parts), np.concatenate(weights)
            z = x @ w
            p = np.exp(z - z.max()) * wt
            p /= p.sum()
            value = x[:, 2]
            order = np.argsort(value)
            cum = np.cumsum(wt[order])
            median = value[order][np.searchsorted(cum, cum[-1] / 2)]
            n += 1
            for k in range(len(x)):
                gap = value[k] - median
                key = ('value', 'over 0.3 below the median' if gap < -.3 else '0.15-0.3 below' if gap < -.15 else '0.05-0.15 below' if gap < -.05 else 'within 0.05' if gap < .05 else '0.05-0.15 above' if gap < .15 else 'over 0.15 above')
                mass[key] += p[k]
                share = (p[k] / wt[k]) * wt.sum()             # one board's probability relative to an even share
                key2 = ('lift', 'over 100 times even' if share > 100 else '30-100' if share > 30 else '10-30' if share > 10 else '3-10' if share > 3 else '1-3' if share > 1 else 'under even')
                mass[key2] += p[k]
                if k == truth:
                    hits[key] += 1
                    hits[key2] += 1
    print(f'{n} held-out searches')
    for kind, labels in (('value', ('over 0.3 below the median', '0.15-0.3 below', '0.05-0.15 below', 'within 0.05', '0.05-0.15 above', 'over 0.15 above')),
                         ('lift', ('over 100 times even', '30-100', '10-30', '3-10', '1-3', 'under even'))):
        print(f"\n{'board value for us against the median board' if kind == 'value' else 'model probability of one board'}")
        for label in labels:
            print(f"  {label:28s} model puts {100 * mass[(kind, label)] / n:5.1f}% of the probability here; the true board was here in {100 * hits[(kind, label)] / n:5.1f}% of searches")


if __name__ == '__main__':
    main()
