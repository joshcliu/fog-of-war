#!/usr/bin/env python3
"""How each top team loses and wins material and kings, from the packed field games (true boards).

  python arena_team_profile.py GAMES.jsonl.gz [TEAM ...]          (needs python-chess; arena_review.py beside it)

GAMES.jsonl.gz as packed by arena_fetch_field.py. Per team (those named, or every team with 60 games): games,
score and draws; per 100 games the exchanges that cost it two or more points, by how the man came to be
taken (it had just captured there, had just moved there, or stood there) and whether it had seen the taker;
how its wins ended (the piece that took the king, the median ply, whether the loser's king had been attacked
or walked in) and how its losses ended; its first move as White and as Black.
"""
import collections
import gzip
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_review import review  # noqa: E402


def kind(e):
    return 'captured into it' if e['took'] else 'moved into it' if e['stood'] == 0 else 'stood there'


def main():
    wanted = set(sys.argv[2:])
    T = collections.defaultdict(collections.Counter)
    takers, win_ply, first = collections.defaultdict(collections.Counter), collections.defaultdict(list), collections.defaultdict(collections.Counter)
    for line in gzip.open(sys.argv[1], 'rt'):
        g = json.loads(line)
        names = {c: g['players'][c]['name'] for c in ('white', 'black')}
        for colour in ('white', 'black'):
            name = names[colour]
            r = review(g, dict(color=colour, result=g['result'], reason=g.get('reason', '')))
            t = T[name]
            t['games'] += 1
            t['points2'] += int(2 * r['score'])
            t['draws'] += r['score'] == .5
            for e in r['events']:
                if e['kind'] != 'lost':
                    continue
                t['lost: ' + kind(e) + (', taker seen' if e['capturer_seen'] else ', taker unseen')] += 1
                t['points lost'] += -e['swing']
                t['exchanges lost'] += 1
            moves = [f['move'] for f in g['frames'][1:]]
            own = moves[0::2] if colour == 'white' else moves[1::2]
            if own:
                first[name][colour + ' ' + own[0]] += 1
            end = r['end']
            if end:
                if end['ours']:
                    t['lost king: ' + ('was attacked' if end['attacked_before'] else 'walked in')] += 1
                else:
                    t['took king'] += 1
                    t['took king: ' + ('it was attacked' if end['attacked_before'] else 'it walked in')] += 1
                    t['took king while level or behind'] += end['lead'] < 3
                    takers[name][end['takers'][:1] or '?'] += 1
                    win_ply[name].append(r['plies'])
    names = [n for n in T if (n in wanted if wanted else T[n]['games'] >= 60)]
    names.sort(key=lambda n: -T[n]['points2'] / T[n]['games'])
    keys = ['lost: captured into it, taker unseen', 'lost: moved into it, taker unseen', 'lost: stood there, taker unseen',
            'lost: captured into it, taker seen', 'lost: moved into it, taker seen', 'lost: stood there, taker seen']
    print('per 100 games: exchanges costing two or more points, by how the man came to be taken')
    print(f"{'team':22s} games score draws | capt-unseen moved-unseen stood-unseen | capt-seen moved-seen stood-seen | all  points")
    for n in names:
        t = T[n]; g = t['games']
        cells = [f"{100 * t[k] / g:6.1f}" for k in keys]
        print(f"{n[:22]:22s} {g:4d} {50 * t['points2'] / g:5.1f}% {100 * t['draws'] / g:4.0f}% | {cells[0]}      {cells[1]}       {cells[2]}   | {cells[3]}   {cells[4]}    {cells[5]}  | {100 * t['exchanges lost'] / g:5.1f} {100 * t['points lost'] / g:6.0f}")
    print('kings: taken per 100 games (after an attack / the king walked in), share taken while level or behind, median ply, by which piece; own king lost per 100 games (attacked / walked in)')
    for n in names:
        t = T[n]; g = t['games']
        by = ' '.join(f"{p}:{c}" for p, c in takers[n].most_common(6))
        print(f"{n[:22]:22s} took {100 * t['took king'] / g:5.1f} ({100 * t['took king: it was attacked'] / g:4.1f} / {100 * t['took king: it walked in'] / g:4.1f}), level-or-behind {t['took king while level or behind'] / max(t['took king'], 1):4.0%}, "
              f"ply {statistics.median(win_ply[n]) if win_ply[n] else 0:.0f}, {by} | lost {100 * (t['lost king: was attacked'] + t['lost king: walked in']) / g:5.1f} ({100 * t['lost king: was attacked'] / g:4.1f} / {100 * t['lost king: walked in'] / g:4.1f})")
    print('first moves')
    for n in names[:8]:
        print(f"{n[:22]:22s} " + ', '.join(f"{k} x{v}" for k, v in first[n].most_common(6)))


if __name__ == '__main__':
    main()
