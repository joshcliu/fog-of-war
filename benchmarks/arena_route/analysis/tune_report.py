#!/usr/bin/env python3
"""Main effects of the tuning study: for each factor, arms at its second level against arms at its first.

Arm names spell the level of every factor, one letter each, capital = second level.

  python tune_report.py runs/tune-v1 [LETTERS]
"""
import collections
import glob
import json
import random
import sys

LABELS = dict(C='keep 1,024 + 512 carried boards (vs 256 + 256)', R='belief 28,000 boards per clock second (vs 2,000)',
              K='spend the clock faster: (clock - 20) / 15 (vs (clock - 30) / 20)', W='three expansion workers (vs two)',
              E='at most 2 s on the first four moves', F='expand replies on every tracked board after moving',
              I='value what each side can see', P='weights 50/25/25, full memory (vs 80/10/10, memory 0.5)',
              X='repair the belief instead of going blind')


def main():
    run = sys.argv[1]
    rows = [json.load(open(f)) for f in glob.glob(f'{run}/games/*.row.json')]
    rows = [r for r in rows if r.get('points') is not None]
    letters = sys.argv[2] if len(sys.argv) > 2 else ''.join(c.upper() for c in rows[0]['arm'])
    pairs = collections.defaultdict(list)
    for r in rows:
        pairs[(r['arm'], r['pair'])].append(r)
    keys = list(pairs)
    score = lambda rs: 100 * sum(r['points'] for r in rs) / max(len(rs), 1)
    print(f'{len(rows)} games, overall {score(rows):.1f}%; candidate failures {sum(1 for r in rows if r.get("failedSide") and (r["failedSide"] == r["color"]))}, '
          f'lowest final clock {min(r["candidateClock"] for r in rows if r.get("candidateClock") is not None):.0f} s')
    rng = random.Random(7)
    samples = [[rng.choice(keys) for _ in keys] for _ in range(500)]
    for index, letter in enumerate(letters):
        on = [r for r in rows if r['arm'][index].isupper()]
        off = [r for r in rows if not r['arm'][index].isupper()]
        diffs = []
        for sample in samples:
            a = [r for k in sample if k[0][index].isupper() for r in pairs[k]]
            b = [r for k in sample if not k[0][index].isupper() for r in pairs[k]]
            if a and b:
                diffs.append(score(a) - score(b))
        diffs.sort()
        clocks = lambda rs: sorted(r['candidateClock'] for r in rs if r.get('candidateClock') is not None)
        print(f'  {letter} {LABELS.get(letter, ""):62s} {score(on):5.1f}% (n={len(on):4d}) vs {score(off):5.1f}% (n={len(off):4d})  '
              f'difference {score(on) - score(off):+5.1f} [{diffs[int(.025 * len(diffs))]:+.1f}, {diffs[int(.975 * len(diffs))]:+.1f}]  '
              f'lowest clock {clocks(on)[0]:.0f} / {clocks(off)[0]:.0f} s')


if __name__ == '__main__':
    main()
