#!/usr/bin/env python3
"""The moves of a team's short wins in the arena (the opening lines it wins with), from public replays.

  python arena_short_lines.py LISTS.json OUT_DIR [PLIES [TOP_N]]

LISTS.json is the cache written by arena_short_games.py for one team. Every listed game the team won by king
capture within PLIES plies (default 16) against a team now ranked TOP_N (20) or better is downloaded once to
OUT_DIR/<id>.json (the repository's rule: replays only when both teams are in the top 20; the team itself
must be in the top TOP_N too). Printed: one line a game (colour, opponent, plies, moves), then the games
grouped by the winner's own moves, most frequent first. Public API, no token, one request every 2.6 s.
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
    plies = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    top = int(sys.argv[4]) if len(sys.argv) > 4 else 20
    os.makedirs(out, exist_ok=True)
    rated = sorted((p for p in data['board']['players'] if p['rating'] is not None), key=lambda p: -p['rating'])
    rank = {p['id']: i + 1 for i, p in enumerate(rated)}
    name = {p['id']: p['name'] for p in rated}
    games, seen = [], set()
    for color in ('white', 'black'):
        for g in data['games'][color]:
            won = (g['result'] == '1-0') == (color == 'white') and g['result'] in ('1-0', '0-1')
            me, other = g[color + 'PlayerId'], g['blackPlayerId' if color == 'white' else 'whitePlayerId']
            if (g['id'] in seen or not won or g['plies'] > plies or g['reason'] != 'King capturable'
                    or rank.get(other, 999) > top or rank.get(me, 999) > top):
                continue
            seen.add(g['id'])
            path = os.path.join(out, g['id'] + '.json')
            if not os.path.exists(path):
                json.dump(get('/api/games/' + g['id']), open(path, 'w'))
            moves = [f['move'] for f in json.load(open(path))['frames'] if f.get('move')]
            games.append((color, rank[other], name[other], moves))
    groups = collections.defaultdict(list)
    for color, r, other, moves in sorted(games, key=lambda x: (x[0] != 'white', x[3])):
        print(f"{color:5s} vs {r:2d} {other[:20]:20s} {len(moves):2d} | {' '.join(moves)}")
        own = moves[0::2] if color == 'white' else moves[1::2]
        groups[(color, ' '.join(own))].append((other, moves))
    print()
    for (color, own), rows in sorted(groups.items(), key=lambda item: -len(item[1])):
        victims = collections.Counter(other for other, _ in rows)
        print(f"{len(rows):2d} x {color:5s} {own}   <- {', '.join(f'{v} {c}' for v, c in victims.most_common())}")


if __name__ == '__main__':
    main()
