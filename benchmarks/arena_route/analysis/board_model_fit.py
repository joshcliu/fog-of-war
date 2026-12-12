#!/usr/bin/env python3
"""Fit a model of which search board is the true one.

Reads the board logs written by a logging build during replays of labelled arena histories
(RUN/rows/*.boards.jsonl: one line per search with the features of the boards consistent with what
the bot had seen and the index of the true board). A conditional logit over the boards of each
search is fitted on four fifths of the histories and scored on the rest: the weight it gives the true
board relative to an even share (1 = no better than even), next to the search's current prior.

  python board_model_fit.py RUN [RUN ...]
"""
import collections
import glob
import json
import math
import sys

import numpy as np

RAW = ['like', 'mass', 'fresh', 'reach', 'value', 'silent', 'hit', 'loose', 'looseWorth', 'undeveloped', 'kingHome', 'pressure', 'prior', 'hidden']
NAMES = ['log plausibility', 'log placement mass', 'fresh board', 'log reach', 'value for us', 'our king under unseen attack',
         'our men attacked unseen', 'of those undefended', 'worth of best undefended / 9', 'enemy back-rank pieces / 7',
         'enemy king at home', 'squares by our king attacked / 8']


def transform(x):
    x = np.asarray(x, dtype=float)
    return np.column_stack([np.log(np.clip(x[:, 0], 1e-4, 1e4)), np.log(np.clip(x[:, 1], 1e-3, 1e3)), x[:, 2],
                            np.log(np.clip(x[:, 3], 1e-3, 1e3)), x[:, 4], x[:, 5], x[:, 6], x[:, 7], x[:, 8] / 9,
                            x[:, 9] / 7, x[:, 10], x[:, 11] / 8])


def main():
    searches, coverage = [], collections.Counter()
    for run in sys.argv[1:]:
        for path in glob.glob(f'{run}/rows/*.boards.jsonl'):
            case = path.split('/')[-1].split('.')[0]
            for line in open(path):
                try:
                    s = json.loads(line)
                except json.JSONDecodeError:
                    continue
                n = len(s['x'])
                size = 'belief up to 100' if s['belief'] <= 100 else '100-10k' if s['belief'] <= 10000 else 'over 10k'
                coverage[(size, 'searches')] += 1
                coverage[(size, 'covered')] += s['truth'] >= 0
                if s['truth'] < 0 or n < 2:
                    continue
                raw = np.asarray(s['x'], dtype=float)
                searches.append((case, transform(raw), s['truth'], raw[:, 12], size))
    for size in ('belief up to 100', '100-10k', 'over 10k'):
        if coverage[(size, 'searches')]:
            print(f"{size:18s} {coverage[(size, 'searches')]:6d} searches, true board among the logged boards in {100 * coverage[(size, 'covered')] / coverage[(size, 'searches')]:.0f}%")
    cases = sorted({s[0] for s in searches})
    held = set(cases[::5])
    train = [s for s in searches if s[0] not in held]
    test = [s for s in searches if s[0] in held]
    print(f'{len(searches)} searches with the true board among at least two boards; fitting on {len(train)}, scoring on {len(test)} from {len(held)} histories')

    def loss(w, items, columns):
        total, grad = 0., np.zeros(len(columns))
        for _, x, y, _, _ in items:
            z = x[:, columns] @ w
            z -= z.max()
            p = np.exp(z)
            p /= p.sum()
            total -= math.log(max(p[y], 1e-12))
            grad += p @ x[:, columns] - x[y, columns]
        return total / len(items), grad / len(items)

    def fit(columns):
        w = np.zeros(len(columns))
        value, grad = loss(w, train, columns)
        rate = 1.
        for _ in range(400):
            step = w - rate * grad
            new_value, new_grad = loss(step, train, columns)
            if new_value < value:
                w, value, grad, rate = step, new_value, new_grad, rate * 1.3
            else:
                rate *= .5
                if rate < 1e-5:
                    break
        return w

    def report(label, nll_of):
        by = collections.defaultdict(list)
        for s in test:
            gain = math.log(len(s[1])) - nll_of(s)
            by['all'].append(gain)
            by[s[4]].append(gain)
        text = ', '.join(f'{k} {math.exp(np.mean(v)):.2f}' for k, v in sorted(by.items()))
        low = np.mean([g < math.log(.25) for g in by['all']])
        print(f"  {label:44s} weight on the true board relative to even (geometric mean): {text}; under a quarter share in {100 * low:.0f}% of searches")

    report('even', lambda s: math.log(len(s[1])))
    report("the search's current prior", lambda s: -math.log(max(s[3][s[2]], 1e-9) / max(s[3].sum(), 1e-9)))
    all_columns = list(range(len(NAMES)))
    for label, columns in (('plausibility only', [0]), ('plausibility + value', [0, 4]), ('all but plausibility and reach', [1, 2, 4, 5, 6, 7, 8, 9, 10, 11]), ('all features', all_columns)):
        w = fit(columns)

        def nll(s, w=w, columns=columns):
            z = s[1][:, columns] @ w
            z -= z.max()
            p = np.exp(z)
            return -math.log(max(p[s[2]] / p.sum(), 1e-12))
        report(label, nll)
        if columns == all_columns:
            for name, weight in zip(NAMES, w):
                print(f'      {name:36s} {weight:+.3f}')
            json.dump(dict(names=NAMES, weights=[float(v) for v in w]), open(f'{sys.argv[1]}/board_model.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
