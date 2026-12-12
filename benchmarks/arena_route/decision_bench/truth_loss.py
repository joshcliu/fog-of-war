#!/usr/bin/env python3
"""What it costs when the true board drops out of a side's belief.

  python truth_loss.py SIDE ARMS RUN [RUN ...]

SIDE (candidate or opponent) must have run with the truth file (an arm with FOW_TRUTH_SHARE=0 is a pure observer).
Per game: the first ply at which a search ran on a belief without the true board (truthInBelief false), the side's
material lead in the position it moved from (pawn 1, knight and bishop 3, rook 5, queen 9), whether the belief was
trimmed or repaired at that search, for how many searches the board stayed out, and whether it came back.
Printed: how many games, when, and the score of those games against a matched expectation: for each such game the
mean score of the games that never lost the true board, were still running at that ply and stood in the same band
of material there (behind by 3 or more, within 2, ahead by 3 or more).
"""
import collections
import glob
import gzip
import json
import os
import statistics
import sys

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}


def lead_of(frame, white):
    for key in ('fen', 'board', 'position'):
        if isinstance(frame.get(key), str):
            board = frame[key].split()[0]
            total = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board)
            return total if white else -total
    raise KeyError(sorted(frame))


def band(lead):
    return 'behind by 3+' if lead <= -3 else 'ahead by 3+' if lead >= 3 else 'within 2'


def main():
    side, arms, runs = sys.argv[1], sys.argv[2], sys.argv[3:]
    arms = None if arms == '*' else set(arms.split(','))
    games = []
    for run in runs:
        for path in sorted(glob.glob(f'{run}/games/*.row.json')):
            row = json.load(open(path))
            if row.get('infra') or (arms and row['arm'] not in arms):
                continue
            stem = path[:-9]
            try:
                frames = json.load(gzip.open(stem + '.json.gz', 'rt'))['frames']
                recs = [json.loads(l) for l in open(f"{run}/metrics/{os.path.basename(stem)}.{side}.jsonl") if l.strip()]
            except OSError:
                continue
            recs = [r.get('metrics', r) for r in recs]
            if not any('truthInBelief' in m for m in recs):
                continue
            white = (row['color'] == 'white') == (side == 'candidate')
            points = float(row['points']) if side == 'candidate' else 1 - float(row['points'])
            leads = [lead_of(f, white) for f in frames]
            first = None
            out = back = 0
            trimmed = repaired = False
            for m in recs:
                if m.get('seq') is None or 'truthInBelief' not in m or m.get('decisionSource') not in ('search', None):
                    continue
                ply = 2 * m['seq'] - (1 if white else 0)
                if not m['truthInBelief']:
                    out += 1
                    if first is None:
                        first = ply
                        trimmed = bool(m.get('approximateBelief'))
                        repaired = (m.get('beliefRepairs') or 0) > 0
                elif first is not None:
                    back += 1
            games.append(dict(arm=row['arm'], plies=int(row['plies']), points=points, leads=leads, first=first, out=out, back=back,
                              trimmed=trimmed, repaired=repaired))
    lost = [g for g in games if g['first'] is not None]
    kept = [g for g in games if g['first'] is None]
    mean = lambda v: 100 * sum(v) / len(v) if v else float('nan')
    print(f'{side}, arms {",".join(sorted(arms)) if arms else "all"}: {len(games)} games with the truth file; '
          f'true board out of the belief at some search in {len(lost)} ({100 * len(lost) / max(1, len(games)):.1f}%)')
    if not lost:
        return
    print(f"  score of those games {mean([g['points'] for g in lost]):.1f}%; of the other {len(kept)} games {mean([g['points'] for g in kept]):.1f}%")
    print('  first search without it, by ply: ' + ', '.join(
        f'{lo}-{hi} {sum(lo <= g["first"] <= hi for g in lost)}' for lo, hi in ((1, 40), (41, 60), (61, 80), (81, 100), (101, 140), (141, 999))))
    print(f"  belief trimmed at that search in {sum(g['trimmed'] for g in lost)} of {len(lost)}, repaired at it in {sum(g['repaired'] for g in lost)}; "
          f"searches without it per game median {statistics.median(g['out'] for g in lost):.0f}; came back in {sum(g['back'] > 0 for g in lost)} games; "
          f"game ended within 10 plies of it in {sum(g['plies'] - g['first'] <= 10 for g in lost)}")
    print('  against the matched expectation (same ply still running, same band of material, true board never lost):')
    total_got = total_exp = 0.
    count = 0
    per = collections.defaultdict(list)
    for g in lost:
        p = g['first']
        at = min(p - 1, len(g['leads']) - 1)
        b = band(g['leads'][at])
        control = [k['points'] for k in kept if k['plies'] >= p and len(k['leads']) > p - 1 and band(k['leads'][p - 1]) == b]
        if len(control) < 10:
            continue
        expected = sum(control) / len(control)
        per[b].append((g['points'], expected))
        total_got += g['points']; total_exp += expected; count += 1
    for b in ('behind by 3+', 'within 2', 'ahead by 3+'):
        v = per.get(b, [])
        if v:
            print(f"    {b:14s} {len(v):4d} games  scored {mean([x[0] for x in v]):5.1f}%  expected {mean([x[1] for x in v]):5.1f}%")
    if count:
        diffs = [x[0] - x[1] for v in per.values() for x in v]
        se = statistics.pstdev(diffs) / len(diffs) ** 0.5 if len(diffs) > 1 else float('nan')
        print(f"    all            {count:4d} games  scored {100 * total_got / count:5.1f}%  expected {100 * total_exp / count:5.1f}%  "
              f"difference {100 * (total_got - total_exp) / count:+.1f} (se {100 * se:.1f})")
        print(f"    over all {len(games)} games that is {100 * (total_got - total_exp) / len(games):+.2f} points")


if __name__ == '__main__':
    main()
