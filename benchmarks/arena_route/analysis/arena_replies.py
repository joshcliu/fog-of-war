#!/usr/bin/env python3
"""How a team's arena opponents open against it, from public replays: do an opening line's conditions arise?

  python arena_replies.py LISTS.json OUT_DIR [TOP_N]

LISTS.json is the cache written by arena_short_games.py for the team (its live version's listed games). Every
game against a team now ranked TOP_N (20) or better is downloaded once to OUT_DIR/<id>.json (the repository's
rule: replays only when both teams are in the top 20; the team itself must be in the top TOP_N too). Printed:

  as White: the team's first move; after 1.d4, the opponents' first move, their first three moves as a set,
            and how many games met the conditions of line q (1...d5; a pawn on e6 within four moves; ...c5
            within two; ...c6 and ...Qa5 within three, which is the line's hole);
  as Black: the opponents' first move, and their first three moves.

By opponent as well as in total. Public API, no token, one request every 2.6 s.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_short_games import get  # noqa: E402


def main():
    data = json.load(open(sys.argv[1]))
    out = sys.argv[2]
    top = int(sys.argv[3]) if len(sys.argv) > 3 else 20
    os.makedirs(out, exist_ok=True)
    rated = sorted((p for p in data['board']['players'] if p.get('rating') is not None), key=lambda p: -p['rating'])
    rank = {p['id']: i + 1 for i, p in enumerate(rated)}
    name = {p['id']: p['name'] for p in rated}
    games, seen = {'white': [], 'black': []}, set()
    for color in ('white', 'black'):
        for g in data['games'][color]:
            me, other = g[color + 'PlayerId'], g['blackPlayerId' if color == 'white' else 'whitePlayerId']
            if g['id'] in seen or g['result'] not in ('1-0', '0-1', '1/2-1/2') or rank.get(other, 999) > top or rank.get(me, 999) > top:
                continue
            seen.add(g['id'])
            path = os.path.join(out, g['id'] + '.json')
            if not os.path.exists(path):
                json.dump(get('/api/games/' + g['id']), open(path, 'w'))
            moves = [f['move'] for f in json.load(open(path))['frames'] if f.get('move')]
            points = .5 if g['result'] == '1/2-1/2' else float((g['result'] == '1-0') == (color == 'white'))
            games[color].append((name[other], rank[other], moves, points))

    def table(title, rows, key, least=1):
        groups = collections.defaultdict(list)
        for row in rows:
            groups[key(row)].append(row[3])
        print(f'  {title} ({len(rows)} games)')
        for k, pts in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            if len(pts) >= least:
                print(f'    {len(pts):3d}  {100 * len(pts) / max(1, len(rows)):5.1f}%  our score {100 * sum(pts) / len(pts):5.1f}%  | {k}')

    white, black = games['white'], games['black']
    print(f"games against the top {top}: {len(white)} as White, {len(black)} as Black")
    print('AS WHITE')
    table('our first move', white, lambda r: r[2][0] if r[2] else '-')
    d4 = [r for r in white if r[2][:1] == ['d2d4']]
    table('after 1.d4: their first move', d4, lambda r: r[2][1] if len(r[2]) > 1 else '-')
    table('after 1.d4: their first three moves (sorted)', d4, lambda r: ' '.join(sorted(r[2][1:6:2])), least=2)
    d5 = [r for r in d4 if r[2][1:2] == ['d7d5']]
    theirs = lambda r, n: r[2][1:2 * n:2]
    counts = collections.Counter()
    by_team = collections.defaultdict(collections.Counter)
    for r in d4:
        t = by_team[f'{r[1]:2d} {r[0][:22]}']
        t['1.d4 games'] += 1
        if r in d5:
            t['1...d5'] += 1
            e6 = 'e7e6' in theirs(r, 4)
            c5 = theirs(r, 2)[1:] == ['c7c5']
            hole = 'd8a5' in theirs(r, 3) and ('c7c6' in theirs(r, 3) or 'c7c5' in theirs(r, 3))
            for label, hit in (('e6 by move 4', e6), ('2...c5', c5), ('c-pawn and Qa5 by move 3', hole)):
                t[label] += hit
                counts[label] += hit
    print(f"  line q's conditions: 1.d4 played in {len(d4)} games; 1...d5 in {len(d5)} of them; then a pawn on e6 within four moves "
          f"in {counts['e6 by move 4']}, 2...c5 in {counts['2...c5']}, c-pawn and ...Qa5 within three moves in {counts['c-pawn and Qa5 by move 3']}")
    print('  by opponent (rank, name): 1.d4 games / 1...d5 / e6 by move 4 / 2...c5 / c-pawn and Qa5 by move 3')
    for team, t in sorted(by_team.items()):
        print(f"    {team:26s} {t['1.d4 games']:3d} {t['1...d5']:3d} {t['e6 by move 4']:3d} {t['2...c5']:3d} {t['c-pawn and Qa5 by move 3']:3d}")
    print('AS BLACK')
    table('their first move', black, lambda r: r[2][0] if r[2] else '-')
    table('their first three moves', black, lambda r: ' '.join(r[2][0:6:2]), least=2)
    by_team = collections.defaultdict(collections.Counter)
    for r in black:
        t = by_team[f'{r[1]:2d} {r[0][:22]}']
        t['games'] += 1
        t[r[2][0] if r[2] else '-'] += 1
    print('  by opponent (rank, name): games, first moves')
    for team, t in sorted(by_team.items()):
        n = t.pop('games')
        print(f"    {team:26s} {n:3d}  " + ', '.join(f'{m} {c}' for m, c in t.most_common(4)))


if __name__ == '__main__':
    main()
