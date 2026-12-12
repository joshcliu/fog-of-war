#!/usr/bin/env python3
"""Does the search's own value for a board identify the true board better than the one-move engine value?

Reads the end-of-search lines of the board logs (RUN/rows/*.boards.jsonl with "final": true): for each
search board its features, the one-move value it had when the search started and the value the search
reached for it. Conditional logits over the boards of a search are fitted on four fifths of the
histories and scored on the rest by the weight they give the true board relative to an even share.

  python board_model_fit3.py RUN [RUN ...]
"""
import collections
import glob
import json
import math
import sys

import numpy as np

COLUMNS = ['log plausibility', 'carried over', 'one-move value', 'searched value', 'enemy back-rank pieces / 7', 'enemy king at home',
           'our king under unseen attack', 'our men attacked unseen', 'of those undefended', 'log search reach']


def transform(x):
    x = np.asarray(x, dtype=float)
    return np.column_stack([np.log(np.clip(x[:, 0], 1e-4, 1e4)), 1 - x[:, 2], x[:, 4], x[:, 14], x[:, 9] / 7, x[:, 10], x[:, 5], x[:, 6], x[:, 7],
                            np.log(np.clip(x[:, 16], 1e-3, 1e3))])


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
                if not s.get('final') or s['truth'] < 0 or len(s['x']) < 2:
                    continue
                searches.append((case, transform(s['x']), s['truth'], s['belief']))
    cases = sorted({s[0] for s in searches})
    held = set(cases[::5])
    train = [s for s in searches if s[0] not in held]
    test = [s for s in searches if s[0] in held]
    print(f'{len(searches)} searches with the true board among at least two boards; fitting on {len(train)}, scoring on {len(test)} from {len(held)} histories')

    def loss(w, items, columns):
        total, grad = 0., np.zeros(len(columns))
        for _, x, y, _ in items:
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

    for label, columns in (('plausibility and carried only', [0, 1]), ('+ one-move value', [0, 1, 2]), ('+ searched value instead', [0, 1, 3]),
                           ('+ both values', [0, 1, 2, 3]), ('one-move value, all else', [0, 1, 2, 4, 5, 6, 7, 8]),
                           ('searched value, all else', [0, 1, 3, 4, 5, 6, 7, 8]), ('everything', list(range(len(COLUMNS)))),
                           ('search reach only', [9])):
        w = fit(columns)
        by = collections.defaultdict(list)
        for _, x, y, belief in test:
            z = x[:, columns] @ w
            z -= z.max()
            p = np.exp(z)
            gain = math.log(len(x)) + math.log(max(p[y] / p.sum(), 1e-12))
            by['all'].append(gain)
            by['belief over 100' if belief > 100 else 'belief up to 100'].append(gain)
        print(f"  {label:32s} weight on the true board relative to even: " + ', '.join(f'{k} {math.exp(np.mean(v)):.2f}' for k, v in sorted(by.items()))
              + '   weights ' + ' '.join(f'{COLUMNS[c].split()[0]}={v:+.2f}' for c, v in zip(columns, w)))


if __name__ == '__main__':
    main()
