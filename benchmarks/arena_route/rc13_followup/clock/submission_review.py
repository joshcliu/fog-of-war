"""Describe live clock matchups using first completions and color-reversed referee clocks."""
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import mean
import sys


def interval(pair_scores):
    if not pair_scores:
        return None
    rng = Random(20261130)
    estimates = sorted(mean(rng.choices(pair_scores, k=len(pair_scores))) for _ in range(4000))
    return [round(estimates[99], 5), round(estimates[3899], 5)]


def turn_costs(directory, row):
    stem = f"{row['arm']}-{row['pair']:03d}-{row['color']}"
    raw = (directory / 'games' / (stem + '.json.gz')).read_bytes()
    game = json.loads(gzip.decompress(raw))
    frames = game['frames']
    if (game['result'], game['reason'], game['timeControl'], len(frames) - 1) != (
            row['result'], row['reason'], {'baseSeconds': 180, 'incrementSeconds': 2}, row['plies']):
        raise ValueError(f'Replay disagrees with ledger for {stem}')
    costs = [[], []]
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        side = ply % 2
        if abs(before['clocks'][1-side] - after['clocks'][1-side]) > 0.0001:
            raise ValueError(f'Nonmoving clock changed in {stem}')
        charged = before['clocks'][side] + 2 - after['clocks'][side]
        if charged < -0.0001:
            raise ValueError(f'Negative move cost in {stem}')
        costs[side].append(charged)
    candidate = int(row['color'] == 'black')
    for side, key in [(candidate, 'candidateClock'), (1-candidate, 'opponentClock')]:
        if abs(frames[-1]['clocks'][side] - row[key]) > 0.0001:
            raise ValueError(f'Final clock disagrees in {stem}')
    return costs, hashlib.sha256(raw).hexdigest()


def audit(directory):
    ledgers = (directory / 'rows.jsonl').read_bytes()
    slots = defaultdict(dict)
    infra = []
    for line in ledgers.splitlines():
        row = json.loads(line)
        if row['infra']:
            infra.append([row['arm'], row['pair'], row['color']])
            continue
        if row['points'] not in (0, .5, 1) or row['color'] not in ('white', 'black'):
            raise ValueError('Unexpected result')
        slots[row['arm']].setdefault((row['pair'], row['color']), row)
    result = dict(asOf=datetime.now(timezone.utc).isoformat(),
                  inputLedgerSha256=hashlib.sha256(ledgers).hexdigest(), infra=infra, arms={})
    for arm, rows in sorted(slots.items()):
        pairs = sorted({p for p, _ in rows if (p,'white') in rows and (p,'black') in rows})
        points = [mean(rows[p,c]['points'] for c in ('white','black')) for p in pairs]
        failures = [[r['pair'], r['color'], r['reason'], r['failedSide']] for r in rows.values()
                    if r['failedSide'] is not None]
        phase_data = defaultdict(list)
        fingerprints = {}
        for p in pairs:
            if any(rows[p,c]['failedSide'] is not None for c in ('white','black')):
                continue
            games = {}
            for c in ('white','black'):
                games[c], fingerprints[f'{p}-{c}'] = turn_costs(directory, rows[p,c])
            for lo, hi in ((1,10),(11,20),(21,30),(31,45),(46,60),(61,100000)):
                colors = []
                for side, (challenger, control) in enumerate((('white','black'),('black','white'))):
                    a = games[challenger][side][lo-1:hi]
                    b = games[control][side][lo-1:hi]
                    n = min(len(a),len(b))
                    if n:
                        colors.append((mean(a[:n]),mean(b[:n])))
                if len(colors) == 2:
                    phase_data[lo].append([mean(x[i] for x in colors) for i in range(2)])
        result['arms'][arm] = dict(games=len(rows), points=sum(r['points'] for r in rows.values()),
            wins=sum(r['points']==1 for r in rows.values()), failures=failures,
            lowestFinalBank=min(r['candidateClock'] for r in rows.values()),
            completeStrengthPairs=len(pairs), completePairScore=mean(points) if points else None,
            paired95=interval(points),
            timingPairs=len(fingerprints)//2, timingReplayHashes=fingerprints,
            secondsPerMoveMatched={lo:dict(pairs=len(obs),candidate=mean(x[0] for x in obs),
                                           stock=mean(x[1] for x in obs)) for lo,obs in phase_data.items()})
    return result


if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
