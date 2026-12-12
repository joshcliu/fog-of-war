#!/usr/bin/env python3
"""Fit one model of which compatible board is the true one, over search boards and the rest of the belief.

Reads board logs with a scan sample (RUN/rows/*.boards.jsonl): per search, the search boards and up to
48 random compatible boards outside them (each standing for rest/sample boards), all valued by the
engine, plus the true board wherever it was. A conditional logit over the whole belief is fitted on
four fifths of the histories. Scored on the rest:
  - weight on the true board relative to an even share of the belief;
  - for searches where the true board was outside the search boards, how often it would rank in the
    top 64 or 256 of the outside boards by the model's score (against picking at random).

  python board_model_fit2.py RUN [RUN ...]
"""
import collections
import glob
import json
import math
import sys

import numpy as np

NAMES = ['is a search board', 'log plausibility (search boards)', 'value for us', 'our king under unseen attack',
         'our men attacked unseen', 'of those undefended', 'worth of best undefended / 9', 'enemy back-rank pieces / 7',
         'enemy king at home', 'squares by our king attacked / 8', 'carried over (not fresh)']


def transform(x, root):
    x = np.asarray(x, dtype=float)
    r = 1. if root else 0.
    return np.column_stack([np.full(len(x), r), r * np.log(np.clip(x[:, 0], 1e-4, 1e4)), x[:, 4], x[:, 5], x[:, 6], x[:, 7],
                            x[:, 8] / 9, x[:, 9] / 7, x[:, 10], x[:, 11] / 8, r * (1 - x[:, 2])])


def main():
    searches = []
    for run in sys.argv[1:]:
        for path in glob.glob(f'{run}/rows/*.boards.jsonl'):
            case = path.split('/')[-1].split('.')[0]
            for line in open(path):
                try:
                    s = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if 'scan' not in s or not s['x']:
                    continue
                roots = transform(s['x'], True)
                scan_rows = s['scan']
                truth_scan = s['scanTruth']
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
                x, w = np.vstack(parts), np.concatenate(weights)
                searches.append(dict(case=case, x=x, logw=np.log(w), truth=truth, total=float(w.sum()), outside=s['truth'] < 0,
                                     roots=len(roots), rest=s['rest'], belief=s['belief'],
                                     prior=np.asarray(s['x'], dtype=float)[:, 12]))
    cases = sorted({s['case'] for s in searches})
    held = set(cases[::5])
    train = [s for s in searches if s['case'] not in held]
    test = [s for s in searches if s['case'] in held]
    outside = sum(s['outside'] for s in searches)
    print(f'{len(searches)} searches with the true board in the belief ({outside} of them outside the search boards); '
          f'fitting on {len(train)}, scoring on {len(test)} from {len(held)} histories')

    def loss(w, items, columns):
        total, grad = 0., np.zeros(len(columns))
        for s in items:
            z = s['x'][:, columns] @ w + s['logw']
            z -= z.max()
            p = np.exp(z)
            p /= p.sum()
            x = s['x'][:, columns]
            # the true board is one board: its own term has weight 1
            zt = s['x'][s['truth'], columns] @ w
            total -= (zt - (np.log(np.exp(s['x'][:, columns] @ w + s['logw'] - (s['x'][:, columns] @ w + s['logw']).max()).sum()) + (s['x'][:, columns] @ w + s['logw']).max()))
            grad += p @ x - x[s['truth']]
        return total / len(items), grad / len(items)

    def fit(columns):
        w = np.zeros(len(columns))
        value, grad = loss(w, train, columns)
        rate = .5
        for _ in range(500):
            step = w - rate * grad
            new_value, new_grad = loss(step, train, columns)
            if new_value < value:
                w, value, grad, rate = step, new_value, new_grad, rate * 1.3
            else:
                rate *= .5
                if rate < 1e-6:
                    break
        return w

    def report(label, w, columns):
        gains, by = [], collections.defaultdict(list)
        top = collections.Counter()
        for s in test:
            z = s['x'][:, columns] @ w
            log_total = np.log(np.exp(z + s['logw'] - (z + s['logw']).max()).sum()) + (z + s['logw']).max()
            gain = (z[s['truth']] - log_total) + math.log(s['total'])          # log of weight relative to an even share
            gains.append(gain)
            size = 'up to 100' if s['belief'] <= 100 else '100-10k' if s['belief'] <= 10000 else 'over 10k'
            by[size].append(gain)
            if s['outside'] and s['rest'] > 0:
                sample = slice(s['roots'], len(z) - 1)
                scores = z[sample]
                if len(scores):
                    ahead = float(np.mean(scores > z[s['truth']])) * s['rest']     # expected boards ranked above the true one
                    top['n'] += 1
                    for k in (64, 256, 1024):
                        top[k] += ahead < k
                        top[('random', k)] += min(1., k / max(s['rest'], 1))
        text = ', '.join(f'{k} {math.exp(np.mean(v)):.2f}' for k, v in sorted(by.items()))
        line = f'  {label:34s} weight on the true board relative to even: all {math.exp(np.mean(gains)):.2f} ({text})'
        if top['n']:
            line += ' | true board outside the search: ' + ', '.join(
                f"in top {k} {100 * top[k] / top['n']:.0f}% (random {100 * top[('random', k)] / top['n']:.0f}%)" for k in (64, 256, 1024))
        print(line)

    all_columns = list(range(len(NAMES)))
    report('even', np.zeros(1), [0])
    for label, columns in (('search board or not', [0, 10]), ('+ plausibility', [0, 1, 10]), ('+ value', [0, 1, 2, 10]), ('all features', all_columns)):
        w = fit(columns)
        report(label, w, columns)
        if columns == all_columns:
            for name, weight in zip(NAMES, w):
                print(f'      {name:36s} {weight:+.3f}')
            json.dump(dict(names=NAMES, weights=[float(v) for v in w]), open(f'{sys.argv[1]}/board_model2.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
