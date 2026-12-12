#!/usr/bin/env python3
"""Per-arm diagnostics of a move-model study from the candidate's per-turn metrics.

  python weight_arms.py RUN

For each arm: how often the true board is tracked and is among the search boards (all turns, and
turns with more than 100 and more than 10,000 compatible boards), the true board's weight in the
belief relative to an even share and its rank, search boards and how many were new, set-up and
belief-update time, search passes and expansions.
"""
import collections
import glob
import json
import math
import sys


def q(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))] if values else float('nan')


def share(flags):
    return f'{100 * sum(flags) / len(flags):5.1f}%' if flags else '    -'


def main():
    run = sys.argv[1]
    arms = collections.defaultdict(lambda: collections.defaultdict(list))
    games = collections.defaultdict(lambda: collections.defaultdict(float))
    for path in glob.glob(f'{run}/metrics/*.candidate.jsonl'):
        name = path.split('/')[-1]
        arm = name.split('-')[0]
        for line in open(path):
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if 'rootWorlds' not in m or m.get('empty') or 'truthPrior' not in m:
                continue
            a = arms[arm]
            boards = m.get('positions') or 0
            found = m['truthPrior'] >= 0
            a['tracked'].append(bool(m.get('truthInBelief')))
            a['in'].append(found)
            if boards > 100:
                a['in100'].append(found)
            if boards > 10000:
                a['in10k'].append(found)
            if m.get('truthBeliefLift', -1) > 0:
                a['lift'].append(m['truthBeliefLift'])
                a['rank'].append(m.get('truthBeliefRank', 0))
            for key in ('rootWorlds', 'freshWorlds', 'constructionSeconds', 'iterations', 'loopExpansions', 'searchSeconds', 'positions', 'kingCheckSeconds'):
                a[key].append(m.get(key, 0) or 0)
            games[arm][name] += m.get('beliefSeconds', 0) or 0
    print(f"{'arm':10s}{'turns':>7s}{'tracked':>9s}{'among search boards':>21s}{'>100':>8s}{'>10k':>8s}{'belief weight':>15s}{'median rank':>13s}"
          f"{'boards':>8s}{'new':>6s}{'set-up s':>10s}{'90th':>6s}{'passes':>8s}{'expansions':>12s}{'search s':>10s}{'update s/game':>15s}{'90th':>7s}")
    for arm in sorted(arms):
        a = arms[arm]
        lift = math.exp(sum(math.log(x) for x in a['lift']) / len(a['lift'])) if a['lift'] else float('nan')
        per_game = list(games[arm].values())
        print(f"{arm:10s}{len(a['in']):7d}{share(a['tracked']):>9s}{share(a['in']):>21s}{share(a['in100']):>8s}{share(a['in10k']):>8s}{lift:15.2f}{q(a['rank'], .5):13.0f}"
              f"{q(a['rootWorlds'], .5):8.0f}{q(a['freshWorlds'], .5):6.0f}{q(a['constructionSeconds'], .5):10.2f}{q(a['constructionSeconds'], .9):6.2f}"
              f"{q(a['iterations'], .5):8.0f}{q(a['loopExpansions'], .5):12.0f}{q(a['searchSeconds'], .5):10.1f}{q(per_game, .5):15.1f}{q(per_game, .9):7.1f}")


if __name__ == '__main__':
    main()
