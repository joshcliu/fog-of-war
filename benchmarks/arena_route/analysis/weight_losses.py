#!/usr/bin/env python3
"""How the candidate's lost games ended in a move-model study, from its last logged turn.

  python weight_losses.py RUN [ARM ...]

For every game the candidate lost by leaving its king capturable: at the losing move, how many boards
were compatible, whether the true board was tracked and among the search boards, its weight and rank
in the belief and its total prior among the search boards, and (when the king check ran) the chance
of losing the king that the whole belief and the search boards gave the move played.
"""
import collections
import glob
import json
import sys


def q(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))] if values else float('nan')


def main():
    run, wanted = sys.argv[1], set(sys.argv[2:])
    rows = [json.loads(line) for line in open(f'{run}/rows.jsonl')]
    by = collections.defaultdict(list)
    counts = collections.defaultdict(collections.Counter)
    for row in rows:
        if row.get('infra') or (wanted and row['arm'] not in wanted):
            continue
        arm = row['arm']
        counts[arm]['games'] += 1
        counts[arm]['lost'] += row['points'] == 0
        counts[arm][f"lost: {row.get('reason')}"] += row['points'] == 0
        if row['points'] != 0 or row.get('reason') != 'King capturable':
            continue
        name = f"{run}/metrics/{arm}-{row['pair']:03d}-{row['color']}.candidate.jsonl"
        last = None
        for path in glob.glob(name):
            for line in open(path):
                try:
                    m = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if 'choice' in m:
                    last = m
        if last is None:
            counts[arm]['no log'] += 1
            continue
        by[arm].append(last)
    for arm in sorted(counts):
        c, turns = counts[arm], by[arm]
        print(f"{arm}: {c['games']} games, {c['lost']} lost ({', '.join(f'{k[6:]} {v}' for k, v in c.items() if k.startswith('lost: ') and v)}); "
              f"{len(turns)} king losses with a log")
        if not turns:
            continue
        searched = [m for m in turns if 'rootWorlds' in m and not m.get('empty')]
        tracked = [m for m in searched if m.get('truthInBelief')]
        among = [m for m in searched if m.get('truthPrior', -1) >= 0]
        print(f"  no search at the losing move (empty belief or out of time): {len(turns) - len(searched)}")
        print(f"  true board tracked: {len(tracked)} of {len(searched)}; among the search boards: {len(among)} of {len(searched)}")
        for label, group in (('true board among the search boards', among), ('tracked but not among them', [m for m in tracked if m.get('truthPrior', -1) < 0])):
            if not group:
                continue
            print(f"  {label} ({len(group)}): compatible boards median {q([m.get('positions', 0) for m in group], .5):.0f}, "
                  f"weight vs even median {q([m.get('truthBeliefLift', -1) for m in group], .5):.2f}, rank median {q([m.get('truthBeliefRank', -1) for m in group], .5):.0f}, "
                  f"total prior median {q([m.get('truthPriorAll', m.get('truthPrior', -1)) for m in group], .5):.4f}, "
                  f"prior under 1%: {sum(m.get('truthPriorAll', m.get('truthPrior', -1)) < .01 for m in group)}, over 10%: {sum(m.get('truthPriorAll', m.get('truthPrior', -1)) > .1 for m in group)}")
        checked = [m for m in searched if 'kingRiskWhole' in m]
        if checked:
            print(f"  king check ran on {len(checked)}: chance of losing the king for the move played, whole belief median {q([m['kingRiskWhole'] for m in checked], .5):.3f} "
                  f"(zero on {sum(m['kingRiskWhole'] == 0 for m in checked)}, over 5% on {sum(m['kingRiskWhole'] > .05 for m in checked)}); "
                  f"safest move's chance median {q([m.get('kingRiskLeast', 0) for m in checked], .5):.3f}; replaced {sum(bool(m.get('kingOverride')) for m in checked)}")


if __name__ == '__main__':
    main()
