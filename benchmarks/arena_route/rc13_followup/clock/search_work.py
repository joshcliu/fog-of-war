"""Audit the amount of measured solver work on each move of aligned stock-clock games."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

from simulator import phase


def keyed(path):
    games = {}
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            item = json.loads(line)
            key = tuple(item[k] for k in ('study', 'arm', 'pair', 'color'))
            if key in games:
                raise ValueError(('Duplicate slot', key))
            games[key] = item
    return games


def summarize(rows):
    return dict(searchDecisions=len(rows),
                medianIterations=median(r['iterations'] for r in rows),
                medianLoopExpansions=median(r['loopExpansions'] for r in rows),
                medianRoots=median(r['rootWorlds'] for r in rows),
                sizeGuardHits=sum(r['growthStopped'] for r in rows),
                zeroExpansion=sum(r['loopExpansions'] == 0 for r in rows),
                latePreferenceChange=sum(r['topChanges'] > 0 and
                                         r['topStableAt'] >= .5*r['loopSeconds'] for r in rows),
                longestHeldDiffers=sum(r['heldDiffers'] for r in rows))


def main(aligned, telemetry):
    clock, work = keyed(aligned), keyed(telemetry)
    if clock.keys() != work.keys():
        raise ValueError('Slot inventories differ')
    groups = defaultdict(list)
    skipped = Counter()
    excluded = {}
    for key, game in clock.items():
        if game['excluded']:
            excluded[str(key)] = game['excluded']
            continue
        logged = work[key]
        if len(game['turns']) != len(logged['turns']):
            raise ValueError(('Turn count', key))
        for n, (times, values) in enumerate(zip(game['turns'], logged['turns']), 1):
            cl = dict(zip(game['columns'], times))
            row = dict(zip(logged['fields'], values))
            if row['decision'] != n or row['positions'] != cl['positions'] or abs(row['bank'] - cl['bank']) > 1e-5:
                raise ValueError(('Turn mismatch', key, n))
            if not cl['searchSeconds']:
                skipped[cl['decisionSource']] += 1
                continue
            if any(row[f] is None for f in logged['fields']) or row['loopSeconds'] <= 0:
                raise ValueError(('Incomplete search', key, n))
            if row['topStableAt'] > row['loopSeconds'] or row['topStableAt'] < 0:
                raise ValueError(('Invalid search timing', key, n))
            groups['all', phase(n)].append(row)
            groups[key[0], phase(n)].append(row)
    results = defaultdict(dict)
    for (panel, stage), rows in sorted(groups.items()):
        results[panel][stage] = summarize(rows)
    return dict(slots=len(clock), excluded=excluded, turnsWithoutSearch=skipped, results=results,
                inputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (aligned,telemetry)})


if __name__ == '__main__':
    print(json.dumps(main(*map(Path, sys.argv[1:])), indent=2))
