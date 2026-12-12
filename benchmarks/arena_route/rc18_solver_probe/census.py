"""Necessary signatures of uniform final policies in archived submitted-clock games."""
from collections import Counter
from pathlib import Path
import json
import math
import os
import sys
import time

RUNS = Path('/mnt/md0/jcliu/fow-arena-route/runs')


def census():
    sys.path.insert(0, str(RUNS/'rc13-clock-validation-20261130-v1/capacity'))
    from capacity import available
    slot = []
    while not slot:
        slot = available(1, [])
        if not slot:
            time.sleep(15)
    cpu, handles = slot[0]
    os.sched_setaffinity(0, cpu)
    root = RUNS/'rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19'
    records = sorted((root/'metrics').glob('stock-*.candidate.jsonl'))
    if len(records) != 768:
        raise ValueError(('Incomplete stock panel', len(records)))
    counts = Counter()
    divisors = Counter()
    hits = []
    for p in records:
        lines = [json.loads(s) for s in p.read_text().splitlines() if s]
        for r in lines:
            if r.get('decisionSource') != 'search':
                continue
            counts['search'] += 1
            ordinary = (r.get('pmax', 0) > 0 and not r.get('kingOverride') and
                        r.get('move') == r.get('lastMove'))
            counts['ordinary'] += int(ordinary)
            share = r['lastShare']
            if share <= 0:
                continue
            divisor = round(1./share)
            if divisor < 2 or not math.isclose(share, 1./divisor, rel_tol=0., abs_tol=1e-12):
                continue
            counts['reciprocal'] += 1
            counts['ordinaryReciprocal'] += int(ordinary)
            counts['ordinaryDisagreesWithMean'] += int(ordinary and r['meanMove'] != r['lastMove'])
            divisors[divisor] += 1
            hits.append([p.name.split('.')[0], r['decision'], divisor, ordinary, r['lastMove'], r['meanMove']])
    for h in handles:
        h.close()
    return dict(games=len(records), counts=counts, divisors=divisors, hits=hits)


if __name__ == '__main__':
    print(json.dumps(census(), separators=(',', ':')))
