#!/usr/bin/env python3
"""What each seat sees and how large its belief is, turn by turn, from bench cases and a belief replay.

  python seat_vision.py CASES.jsonl.gz BELIEF.txt TEAM

For the cases' own side (the seat), using every turn of every case once per game (the longest case of a game):
enemy men in view at the decision, squares hidden, and from the belief replay the number of compatible boards
and the true board's weight against an even share. Split into games against TEAM and against others, by ply
band. The men actually on the board come from the case's true boards, so "seen" is also given as a share.
"""
import collections
import gzip
import json
import statistics
import sys


def main():
    team = sys.argv[3]
    belief = collections.defaultdict(dict)
    for line in open(sys.argv[2]):
        p = line.split()
        if len(p) < 7:
            continue
        try:
            belief[p[0]][int(p[2])] = (int(p[3]), int(p[4]), float(p[5]), int(p[6]))
        except ValueError:
            continue
    # one case per game side: the longest among those the belief replay covers, so that the belief columns and
    # the vision columns come from the same games (cases not replayed are left out altogether)
    best = {}
    for line in gzip.open(sys.argv[1], 'rt'):
        c = json.loads(line)
        if c['id'] not in belief:
            continue
        key = (c['arenaId'], c['color'])
        if key not in best or len(c['turns']) > len(best[key]['turns']):
            best[key] = c
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    games = collections.Counter()
    for (arena, color), c in best.items():
        group = 'against ' + team if team in (c.get('opponent') or '') else 'against others'
        games[group] += 1
        white = color == 'white'
        series = belief.get(c['id'], {})
        truths = c.get('truths') or []
        for number, turn in enumerate(c['turns']):
            views = turn.get('views') or []
            if not views:
                continue
            view = views[-1]
            enemy = sum(1 for ch in view if ch.isalpha() and (ch.islower() if white else ch.isupper()))
            hidden = view.count('?')
            ply = 2 * number + (0 if white else 1)
            band = min(ply // 20, 4)
            o = out[group][band]
            total = None
            if number < len(truths):
                placement = truths[number].split()[0]
                total = sum(1 for ch in placement if ch.isalpha() and (ch.islower() if white else ch.isupper()))
            b = series.get(ply) or series.get(number)
            o.append((enemy, hidden, total, b))
    for group in sorted(out):
        print(f'{group}: {games[group]} game sides')
        for band in sorted(out[group]):
            rows = out[group][band]
            seen = statistics.mean(r[0] for r in rows)
            tot = [r[2] for r in rows if r[2]]
            share = sum(r[0] for r in rows if r[2]) / max(1, sum(tot))
            bs = [r[3] for r in rows if r[3]]
            line = (f"   ply {20 * band:3d}{'+' if band == 4 else '-' + str(20 * band + 19):4s} turns {len(rows):5d}  enemy men in view {seen:5.2f}"
                    f" of {statistics.mean(tot) if tot else 0:5.2f} ({100 * share:4.1f}%)  squares hidden {statistics.mean(r[1] for r in rows):5.1f}")
            if bs:
                held = [b for b in bs if b[1]]
                line += (f"  boards median {statistics.median(b[0] for b in bs):8.0f}  held {100 * len(held) / len(bs):5.1f}%"
                         f"  in 256 {100 * sum(1 for b in held if b[3] < 256) / len(bs):5.1f}%  weight x even median {statistics.median(b[2] if b[1] else 0. for b in bs):6.2f}")
            print(line)


main()
