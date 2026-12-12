#!/usr/bin/env python3
"""How the belief ages over a game: size, trimming, and (where the side has a truth file) where the true board stands.

  python belief_by_ply.py SIDE ARMS RUN [RUN ...]

SIDE is candidate or opponent; ARMS a comma list or '*'. Reads RUN/games/*.row.json and RUN/metrics/ARM-PAIR-COLOR.SIDE.jsonl.
Per band of the game's ply (the side's own move number times two): searches, the belief's peak size during the update
(median, share at the keep cap; NOT the size the search runs on, which is the later column "boards at search"),
share of searches on a trimmed belief (approximateBelief), share in which the belief was repaired, the effective
number of boards by weight; and for a side that has the truth file (the board-told opponent, or an arm run with
FOW_TRUTH_SHARE=0): how often the true board is still in the belief, how often it is outside the 128 and the 256
heaviest boards, its weight against an even share (median; share under 1).
Second table, per game that reached ply 80: the side's score by whether its belief had been trimmed by ply 60.
"""
import collections
import glob
import json
import os
import statistics
import sys

BANDS = ((1, 20), (21, 40), (41, 50), (51, 60), (61, 80), (81, 100), (101, 140), (141, 999))


def main():
    side, arms, runs = sys.argv[1], sys.argv[2], sys.argv[3:]
    arms = None if arms == '*' else set(arms.split(','))
    band = collections.defaultdict(lambda: collections.defaultdict(list))
    late = collections.defaultdict(list)
    games = 0
    for run in runs:
        for path in sorted(glob.glob(f'{run}/games/*.row.json')):
            row = json.load(open(path))
            if row.get('infra') or (arms and row['arm'] not in arms):
                continue
            stem = os.path.basename(path)[:-9]
            try:
                recs = [json.loads(l) for l in open(f'{run}/metrics/{stem}.{side}.jsonl') if l.strip()]
            except OSError:
                continue
            recs = [r.get('metrics', r) for r in recs]
            if not recs:
                continue
            games += 1
            white = (row['color'] == 'white') == (side == 'candidate')
            points = float(row['points']) if side == 'candidate' else 1 - float(row['points'])
            trimmed_by_60 = lost_by_60 = False
            for m in recs:
                seq = m.get('seq')
                if seq is None or m.get('decisionSource') not in ('search', None):
                    continue
                ply = 2 * seq - (1 if white else 0)
                b = next((lo, hi) for lo, hi in BANDS if lo <= ply <= hi)
                d = band[b]
                peak, keep = m.get('beliefPeak', 0), m.get('beliefKeep', 100000)
                d['size'].append(peak)
                if m.get('positions'):
                    d['boards'].append(m['positions'])
                d['cap'].append(peak >= keep)
                d['approx'].append(bool(m.get('approximateBelief')))
                d['repair'].append((m.get('beliefRepairs') or 0) > 0)
                if m.get('beliefEffective'):
                    d['eff'].append(m['beliefEffective'])
                if 'truthInBelief' in m:
                    inside = bool(m['truthInBelief'])
                    d['in'].append(inside)
                    if inside and m.get('truthBeliefRank', -1) >= 0:
                        d['out128'].append(m['truthBeliefRank'] >= 128)
                        d['out256'].append(m['truthBeliefRank'] >= 256)
                        d['lift'].append(m['truthBeliefLift'])
                    if not inside and ply <= 60:
                        lost_by_60 = True
                if ply <= 60 and m.get('approximateBelief'):
                    trimmed_by_60 = True
            if int(row['plies']) >= 80:
                late[('trimmed by ply 60' if trimmed_by_60 else 'exact to ply 60')].append(points)
                if any('in' in band[b] for b in band):
                    late[('true board lost by ply 60' if lost_by_60 else 'true board held to ply 60')].append(points)
    share = lambda v: f'{100 * sum(v) / len(v):5.1f}%' if v else '   n/a'
    print(f'{side}, arms {",".join(sorted(arms)) if arms else "all"}: {games} games')
    print('  ply       searches   peak median   at cap  trimmed  repaired  effective   boards at search   true board: in belief  outside 128  outside 256  weight/even median  under 1')
    for b in BANDS:
        d = band.get(b)
        if not d:
            continue
        lift = d.get('lift', [])
        print(f"  {b[0]:3d}-{b[1]:<4d} {len(d['size']):8d}   {statistics.median(d['size']):11.0f}   {share(d['cap'])}   {share(d['approx'])}    {share(d['repair'])}   "
              f"{statistics.median(d['eff']) if d.get('eff') else 0:8.0f}   {statistics.median(d['boards']) if d.get('boards') else 0:12.0f}                {share(d.get('in', []))}       {share(d.get('out128', []))}       {share(d.get('out256', []))}"
              f"        {statistics.median(lift) if lift else float('nan'):10.2f}   {share([x < 1 for x in lift])}")
    print('  games that reached ply 80:')
    for key, v in sorted(late.items()):
        print(f'    {key:28s} {len(v):5d} games  score {100 * sum(v) / len(v):5.1f}%')


if __name__ == '__main__':
    main()
