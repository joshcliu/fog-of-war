#!/usr/bin/env python3
"""Which way of choosing the final move agrees best with a long search?

Reads replay runs made on the same decision cases by a build that reports, for each search, the top
move of the solver's last pass (lastMove), the move with the most weight in the strategy averaged over
the second half of the search (meanMove) and the move that was on top for the longest (heldMove).
A rule's score is the share of long reference searches whose decision it matches, averaged over cases.

  rules.py REFERENCE_RUN[,REFERENCE_RUN...] RUN [RUN ...]
"""
import json
import random
import sys

RULES = ('lastMove', 'meanMove', 'heldMove')


def load(run):
    rows = {}
    for line in open(f'{run}/rows.jsonl'):
        row = json.loads(line)
        m = row.get('metrics') or {}
        if not row.get('error') and row.get('source') == 'search' and all(k in m for k in RULES):
            rows[row['id']] = m
    return rows


def main():
    references = [load(run) for run in sys.argv[1].split(',')]
    print(f'{len(references)} reference runs with {[len(r) for r in references]} decided cases')
    for target in ('meanMove', 'lastMove'):
        print(f'\nreference decision = the long search\'s {target}')
        if len(references) > 1:
            common = set.intersection(*(set(r) for r in references))
            same = sum(references[0][i][target] == references[1][i][target] for i in common)
            print(f'  two long searches agree with each other on {100 * same / len(common):.1f}% of {len(common)} cases (the ceiling)')
        for run in sys.argv[2:]:
            rows = load(run)
            ids = sorted(i for i in rows if any(i in r for r in references))
            scores = {rule: [] for rule in RULES}
            for i in ids:
                refs = [r[i][target] for r in references if i in r]
                for rule in RULES:
                    scores[rule].append(sum(rows[i][rule] == x for x in refs) / len(refs))
            rng = random.Random(4)
            picks = [[rng.randrange(len(ids)) for _ in ids] for _ in range(400)]
            line = f'  {run:26s} n={len(ids):4d}'
            for rule in RULES:
                s = scores[rule]
                boot = sorted(sum(s[k] for k in pick) / len(pick) for pick in picks)
                line += f'   {rule[:-4]:5s} {100 * sum(s) / len(s):5.1f}% [{100 * boot[10]:.1f}, {100 * boot[389]:.1f}]'
            for rule in RULES[1:]:
                d = [a - b for a, b in zip(scores[rule], scores['lastMove'])]
                boot = sorted(sum(d[k] for k in pick) / len(pick) for pick in picks)
                line += f'   {rule[:-4]} minus last {100 * sum(d) / len(d):+.1f} [{100 * boot[10]:+.1f}, {100 * boot[389]:+.1f}]'
            differ = sum(rows[i]['meanMove'] != rows[i]['lastMove'] for i in ids)
            print(line + f'   (mean and last differ in {100 * differ / len(ids):.0f}% of cases)')


if __name__ == '__main__':
    main()
