#!/usr/bin/env python3
"""Score search settings by agreement with long reference searches on replayed positions.

  score.py REFERENCE_RUN[,REFERENCE_RUN...] RUN [RUN ...]

Each run is a folder written by silent_check_suite/replay.py on the same cases. A run's score is the
share of reference decisions its own decision matches, averaged over cases (a case with three
reference runs counts each of them). The references' agreement with each other is the ceiling.
"""
import collections
import json
import random
import sys


def load(run):
    rows = {}
    for line in open(f'{run}/rows.jsonl'):
        row = json.loads(line)
        if not row.get('error') and row.get('source') == 'search':
            rows[row['id']] = row['choice']
    return rows


def agreement(choices, references, n=400):
    per_case = []
    for case, choice in choices.items():
        hits = [ref[case] == choice for ref in references if case in ref]
        if hits:
            per_case.append(sum(hits) / len(hits))
    if not per_case:
        return None
    rng = random.Random(1)
    boot = sorted(sum(rng.choice(per_case) for _ in per_case) / len(per_case) for _ in range(n))
    return 100 * sum(per_case) / len(per_case), 100 * boot[int(.025 * n)], 100 * boot[int(.975 * n)], len(per_case)


def main():
    references = [load(run) for run in sys.argv[1].split(',')]
    print(f'{len(references)} reference runs, {min(len(r) for r in references)} to {max(len(r) for r in references)} decided cases each')
    if len(references) > 1:
        for i, ref in enumerate(references):
            others = references[:i] + references[i + 1:]
            score = agreement(ref, others)
            print(f'  reference {i + 1} against the other references: {score[0]:.1f}% [{score[1]:.1f}, {score[2]:.1f}] over {score[3]} cases')
    for run in sys.argv[2:]:
        score = agreement(load(run), references)
        if score:
            print(f'  {run:40s} {score[0]:5.1f}% [{score[1]:.1f}, {score[2]:.1f}] over {score[3]} cases')


if __name__ == '__main__':
    main()
