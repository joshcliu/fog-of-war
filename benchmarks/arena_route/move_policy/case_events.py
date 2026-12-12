#!/usr/bin/env python3
"""Replay cases (observations and own moves up to a decision, true board at the decision) as belief_check events.

  python case_events.py CASES.jsonl.gz [SET ...] > events.txt
"""
import gzip
import json
import sys

sets = set(sys.argv[2:])
with gzip.open(sys.argv[1], 'rt') as handle:
    for line in handle:
        case = json.loads(line)
        if sets and case['set'] not in sets:
            continue
        truths = case.get('truths') or []
        final = case.get('fen') or (truths or [None])[-1]
        if not final:
            continue
        out = [f"G {case['id']} {case['color'][0]}"]
        for number, turn in enumerate(case['turns']):
            out.extend(f'O {view}' for view in turn['views'])
            last = number == len(case['turns']) - 1
            if last:
                out.append(f'T {final}')
            else:
                if number < len(truths):          # labelled cases: the true board at every turn
                    out.append(f'T {truths[number]}')
                out.append(f"A {turn['move']}")
        print('\n'.join(out))
