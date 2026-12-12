#!/usr/bin/env python3
"""How much each team sees around the opponent's king, from saved replays (or a study's games).

  python arena_king_vision.py TEAM VERSIONS "TOP_NAME,TOP_NAME,..." REPLAY_DIR [REPLAY_DIR ...]

A king in view is a king that can be taken, so nobody sees the king itself; what a side can know of it without a
model is what it sees empty. At each of a side's turns from ply 30 on, from its own view in the replay and the
true board:

  ring      squares next to the opponent's king (up to 8) that the side sees, and the share of turns with none
  zone      seen squares among the 24 within two steps of the king
  camp      seen squares on the opponent's three back ranks (of 24)
  lost      turns since the side last saw any square next to the king (median)

Printed for every team with 10 games or more (all versions together), by stage (plies 30-59, 60-89, 90+), and
for TEAM's VERSIONS against the TOP list with the reverse. Reads saved files only (no request).
"""
import collections
import gzip
import json
import os
import sys

import chess

STAGES = [(30, 60), (60, 90), (90, 10**6)]


def games_in(dirs):
    seen = set()
    for d in dirs:
        for f in sorted(os.listdir(d)):
            if f.startswith('.') or f in seen or f in ('fingerprints.json', 'holes.json') or f.endswith('.row.json'):
                continue
            if f.endswith('.json.gz'):
                g = json.load(gzip.open(os.path.join(d, f), 'rt'))
            elif f.endswith('.json'):
                g = json.load(open(os.path.join(d, f)))
            else:
                continue
            seen.add(f)
            if isinstance(g, dict) and 'frames' in g and g.get('result') in ('1-0', '0-1', '1/2-1/2'):
                yield g


def near(square, reach):
    f0, r0 = chess.square_file(square), chess.square_rank(square)
    return [chess.square(f, r) for f in range(max(0, f0 - reach), min(8, f0 + reach + 1))
            for r in range(max(0, r0 - reach), min(8, r0 + reach + 1)) if (f, r) != (f0, r0)]


def main():
    team, versions, top = sys.argv[1], set(sys.argv[2].split(',')), set(sys.argv[3].split(','))
    by_team = collections.defaultdict(lambda: collections.defaultdict(list))
    duel = {'us': collections.defaultdict(list), 'them': collections.defaultdict(list)}
    games = collections.Counter()
    for g in games_in(sys.argv[4:]):
        frames = g['frames']
        names = {'white': g['white'], 'black': g['black']}
        vers = {'white': str(g.get('whiteVersion')), 'black': str(g.get('blackVersion'))}
        for colour, other in (('white', 'black'), ('black', 'white')):
            games[names[colour]] += 1
            ours = names[colour] == team and vers[colour] in versions
            theirs = names[other] == team and vers[other] in versions
            sinks = [by_team[names[colour]]]
            if ours and names[other] in top:
                sinks.append(duel['us'])
            if theirs and names[colour] in top:
                sinks.append(duel['them'])
            king_letter = 'k' if colour == 'white' else 'K'
            camp = range(40, 64) if colour == 'white' else range(0, 24)
            since = 0
            start = 0 if colour == 'white' else 1
            for k in range(start, len(frames) - 1, 2):       # frames[k]: the position before this side's move
                board, view = frames[k]['board'], frames[k][colour]
                at = board.find(king_letter)
                if at < 0:
                    continue
                ring = sum(view[s] != '?' for s in near(at, 1))
                since = 0 if ring else since + 1
                if k < 30:
                    continue
                stage = next(i for i, (lo, hi) in enumerate(STAGES) if lo <= k < hi)
                row = (ring, sum(view[s] != '?' for s in near(at, 2)), sum(view[s] != '?' for s in camp), since)
                for sink in sinks:
                    sink[stage].append(row)
                    sink['all'].append(row)

    def line(label, rows_by):
        parts = []
        for key in (0, 1, 2, 'all'):
            rows = rows_by.get(key, [])
            n = len(rows)
            if not n:
                parts.append(' ' * 39)
                continue
            lost = sorted(r[3] for r in rows)
            parts.append(f"{n:5d} {sum(r[0] for r in rows) / n:4.2f} {100 * sum(r[0] == 0 for r in rows) / n:4.0f}% "
                         f"{sum(r[1] for r in rows) / n:5.2f} {sum(r[2] for r in rows) / n:5.2f} {lost[n // 2]:3d}")
        return f'  {label[:22]:22s} | ' + ' | '.join(parts)

    head = ('  team                   | ' + ' | '.join(f'{name:<39s}' for name in ('plies 30-59', 'plies 60-89', 'plies 90+', 'all from ply 30'))
            + '\n' + ' ' * 27 + ' | '.join(['turns ring none%  zone  camp lost     '] * 4))
    print('ring: squares next to the opponent king that are seen (of 8); none: turns with no such square; zone: seen within two '
          'steps (of 24); camp: seen on its three back ranks (of 24); lost: median turns since a ring square was last seen')
    print('\n1. Every team in these folders, all versions together (teams with 10 games or more)')
    print(head)
    for name, n in games.most_common():
        if n >= 10:
            print(line(name + ('*' if name in top else ''), by_team[name]))
    print(f'\n2. {team} v{"/".join(sorted(versions))} against the listed top teams, and those teams in the same games')
    print(head)
    print(line(team, duel['us']))
    print(line('the top teams', duel['them']))


if __name__ == '__main__':
    main()
