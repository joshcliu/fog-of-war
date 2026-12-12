#!/usr/bin/env python3
"""The fog terms at work, by arm, from a run's candidate metrics (workers fast87 to fast91).

  python fog_metric.py RUN [RUN ...]

shelterUnits: open-line units at our king; runUnits / runUnitsTheirs: stage-weighted unseen advanced pawns, ours
and theirs, on the first board of the belief; slipNodes: nodes so far in the game where the opponent must answer
an attack on its king that it cannot see (cumulative, so the last value of a game and the share of searched
moves on which it grew are given). Speed: expansions per second of the search loop. Reads saved files only.
"""
import collections
import json
import os
import sys

BANDS = [(1, 40), (41, 80), (81, 10**6)]
KEYS = ['shelterUnits', 'runUnits', 'runUnitsTheirs']


def main():
    val = {k: collections.defaultdict(lambda: collections.defaultdict(list)) for k in KEYS}
    speed = collections.defaultdict(list)
    slip_last = collections.defaultdict(list)
    slip_grew = collections.defaultdict(lambda: collections.defaultdict(list))
    games = collections.Counter()
    moves = collections.Counter()
    for run in sys.argv[1:]:
        d = os.path.join(run, 'metrics')
        for f in sorted(os.listdir(d)):
            if not f.endswith('.candidate.jsonl'):
                continue
            arm, _, colour = f[:-len('.candidate.jsonl')].rsplit('-', 2)
            games[arm] += 1
            white = colour == 'white'
            last = 0
            for line in open(os.path.join(d, f)):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if 'seq' not in r:
                    continue
                moves[arm] += 1
                ply = 2 * int(r['seq']) - (1 if white else 0)
                band = next(i for i, (lo, hi) in enumerate(BANDS) if lo <= ply <= hi)
                for k in KEYS:
                    if k in r:
                        val[k][arm][band].append(r[k])
                if 'slipNodes' in r:
                    slip_grew[arm][band].append(r['slipNodes'] > last)
                    last = r['slipNodes']
                if r.get('loopSeconds', 0) > 0.2:
                    speed[arm].append(r.get('loopExpansions', 0) / r['loopSeconds'])
            slip_last[arm].append(last)
    names = ' '.join(f"{lo}-{hi if hi < 10**6 else ''}" for lo, hi in BANDS)
    print(f"by ply band {names}: mean (share of moves above zero)")
    for arm in sorted(games):
        out = [f"  {arm:8s} games {games[arm]:3d} moves {moves[arm]:5d}"]
        for k in KEYS:
            parts = []
            for b in range(len(BANDS)):
                v = val[k][arm].get(b, [])
                parts.append(f"{sum(v) / len(v):.2f} ({100 * sum(x > 0 for x in v) / len(v):.0f}%)" if v else '-')
            out.append(f"{k}: " + ', '.join(parts))
        parts = []
        for b in range(len(BANDS)):
            v = slip_grew[arm].get(b, [])
            parts.append(f"{100 * sum(v) / len(v):.0f}%" if v else '-')
        sl = slip_last[arm]
        out.append(f"slip nodes: grew on {', '.join(parts)} of moves; a game ends with mean {sum(sl) / max(1, len(sl)):.0f}")
        sp = sorted(speed[arm])
        out.append(f"expansions/s median {sp[len(sp) // 2]:.0f}" if sp else 'no speed')
        print(' | '.join(out))


if __name__ == '__main__':
    main()
