#!/usr/bin/env python3
"""Score of each arm of a study so far, with what a release check needs beside it.

  python study_score.py RUN [RUN ...]

Per arm: games, wins-draws-losses, points with a bootstrap interval over seed pairs (both colours of a seed
are one unit; unfinished pairs count as they stand), failures by side, the candidate's lowest and median
final clock, peak memory, and from the candidate's turn logs: games in which it had no compatible board left
at some point, games in which the belief was repaired, and the points scored in each.
"""
import collections
import json
import os
import random
import sys


def main():
    for run in sys.argv[1:]:
        rows = [json.loads(line) for line in open(f'{run}/rows.jsonl')] if os.path.exists(f'{run}/rows.jsonl') else []
        # A game played twice (a restarted runner replaying one that an earlier, draining runner was still finishing) counts once: the first to finish.
        seen, repeats, kept = set(), 0, []
        for r in rows:
            key = (r.get('arm'), r.get('pair'), r.get('color'))
            if key in seen:
                repeats += 1
            else:
                seen.add(key)
                kept.append(r)
        rows = kept
        arms = collections.defaultdict(list)
        for r in rows:
            arms[r['arm']].append(r)
        print(f'{run}: {len(rows)} games' + (f' ({repeats} played twice, counted once)' if repeats else ''))
        for arm, games in sorted(arms.items()):
            pairs = collections.defaultdict(list)
            for r in games:
                pairs[r['pair']].append(r['points'])
            units = list(pairs.values())
            rng = random.Random(5)
            boots = []
            for _ in range(2000):
                pick = [units[rng.randrange(len(units))] for _ in units]
                boots.append(sum(map(sum, pick)) / sum(map(len, pick)))
            boots.sort()
            n = len(games)
            points = sum(r['points'] for r in games)
            wins, draws = sum(r['points'] == 1 for r in games), sum(r['points'] == .5 for r in games)
            clocks = sorted(r['candidateClock'] for r in games)
            fails = collections.Counter(r['failedSide'] for r in games if r.get('failedSide'))
            blind = repaired = 0
            blind_points = repaired_points = 0.
            for r in games:
                path = f"{run}/metrics/{r['arm']}-{r['pair']:03d}-{r['color']}.candidate.jsonl"
                if not os.path.exists(path):
                    continue
                empty = repairs = 0
                for line in open(path):
                    try:
                        m = json.loads(line)
                    except ValueError:
                        continue
                    empty += bool(m.get('empty'))
                    repairs = max(repairs, m.get('beliefRepairs', 0))
                if empty:
                    blind += 1
                    blind_points += r['points']
                if repairs:
                    repaired += 1
                    repaired_points += r['points']
            print(f"  {arm}: {n} games, {wins}-{draws}-{n - wins - draws}, {100 * points / n:.1f}% [{100 * boots[50]:.1f}, {100 * boots[1949]:.1f}]; failures {dict(fails) or 'none'}; "
                  f"final clock lowest {clocks[0]:.0f} s, median {clocks[n // 2]:.0f} s; peak memory {max(r['candidatePeakRssMiB'] for r in games)} MiB; "
                  f"no board left in {blind} games ({blind_points:g} points); belief repaired in {repaired} games ({repaired_points:g} points)")


if __name__ == '__main__':
    main()
