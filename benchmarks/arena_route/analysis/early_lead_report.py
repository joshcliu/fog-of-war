#!/usr/bin/env python3
"""Per-arm report for studies of early thinking time: points, early material and clock use.

  early_lead_report.py RUN [--base ARM]
"""
import argparse
import collections
import glob
import gzip
import json
import random
import statistics as st

VALUE = dict(p=1, n=3, b=3, r=5, q=9, k=0)


def material(board, white):
    return sum(VALUE[c.lower()] for c in board if c.isalpha() and c.isupper() == white)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--base', default='t1')
    a = parser.parse_args()
    arms = collections.defaultdict(dict)
    think = collections.defaultdict(list)
    for row_file in glob.glob(f'{a.run}/games/*.row.json'):
        row = json.load(open(row_file))
        replay = json.load(gzip.open(row_file[:-9] + '.json.gz', 'rt'))
        frames = replay['frames']
        white = row['color'] == 'white'
        side = 0 if white else 1
        lead = {ply: material(frames[ply]['board'], white) - material(frames[ply]['board'], not white)
                for ply in (20, 30, 40) if len(frames) > ply}
        clock50 = frames[50]['clocks'][side] if len(frames) > 50 else None
        arms[row['arm']][(row['pair'], row['color'])] = dict(points=row['points'], lead=lead, clock50=clock50,
                                                             clock=row['candidateClock'], failed=row['failedSide'] == row['color'],
                                                             rss=row.get('candidatePeakRssMiB', 0))
        try:
            turns = [json.loads(line) for line in open(f"{a.run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}.candidate.jsonl")]
        except FileNotFoundError:
            continue
        early = [t['replySeconds'] for t in turns[3:25] if 'replySeconds' in t]
        if early:
            think[row['arm']].append(st.mean(early))
    rng = random.Random(1)

    def mean_ci(values):
        values = list(values)
        if len(values) < 5:
            return 'n/a'
        boots = sorted(st.mean(rng.choice(values) for _ in values) for _ in range(2000))
        return f"{st.mean(values):+.2f} [{boots[50]:+.2f}, {boots[1949]:+.2f}]"

    base = arms.get(a.base, {})
    for arm, games in sorted(arms.items()):
        rows = list(games.values())
        n = len(rows)
        at40 = [r['lead'][40] for r in rows if 40 in r['lead']]
        print(f"{arm:12s} games {n:4d}  score {100 * st.mean(r['points'] for r in rows):5.1f}%  forfeits {sum(r['failed'] for r in rows)}"
              f"  seconds per early move {st.mean(think[arm]) if think[arm] else 0:.2f}")
        print(f"   material lead at ply 20 {mean_ci(r['lead'][20] for r in rows if 20 in r['lead'])}   ply 30 "
              f"{mean_ci(r['lead'][30] for r in rows if 30 in r['lead'])}   ply 40 {mean_ci(at40)}")
        if at40:
            print(f"   three or more up at ply 40: {100 * sum(x >= 3 for x in at40) / len(at40):.0f}%   three or more down: "
                  f"{100 * sum(x <= -3 for x in at40) / len(at40):.0f}%   clock at ply 50 median "
                  f"{st.median(r['clock50'] for r in rows if r['clock50'] is not None):.0f} s, at end {st.median(r['clock'] for r in rows):.0f} s"
                  f" (lowest {min(r['clock'] for r in rows):.0f})   peak memory {max(r['rss'] for r in rows)} MiB")
        if arm != a.base and base:
            shared = [k for k in games if k in base]
            if len(shared) >= 10:
                d_points = [games[k]['points'] - base[k]['points'] for k in shared]
                d_lead = [games[k]['lead'][40] - base[k]['lead'][40] for k in shared if 40 in games[k]['lead'] and 40 in base[k]['lead']]
                print(f"   against {a.base} on {len(shared)} shared games: points {mean_ci(100 * d for d in d_points)}, material at ply 40 {mean_ci(d_lead)}")


if __name__ == '__main__':
    main()
