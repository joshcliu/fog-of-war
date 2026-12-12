#!/usr/bin/env python3
"""Short decisive games of a team's live version, from the arena's public game lists (no replays, no token).

  python arena_short_games.py TEAM [PLIES [CACHE.json]]

For the team's live version, every listed game with fixed colours: the record, and the games decided by
king capture within PLIES plies (default 16): how many it won and lost that way with each colour, and
against whom (the opponent's current rank and its record against the team in all games of the list).
A short game is the mark of an opening line with an unseen queen: the loser never saw what took its king.

With CACHE.json the lists are saved there and reused if the file exists. About one request every 2.5 s.
"""
import collections
import json
import os
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = 'https://6s890.lids.mit.edu'


def get(path, **query):
    for attempt in range(6):
        time.sleep(2.6)
        try:
            request = Request(BASE + path + ('?' + urlencode(query) if query else ''), headers={'User-Agent': 'arena-reader'})
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:              # the server answers 503 when asked too often
            if error.code not in (429, 503) or attempt == 5:
                raise
            time.sleep(max(5 * 2 ** attempt, float(error.headers.get('Retry-After', 0) or 0)))


def listing(team, me, version, color):
    found, cursor = [], None
    for _ in range(12):
        query = {color: f'{team} v{version}', 'colors': 'fixed', 'limit': 100, 'sort': 'played', 'order': 'desc'}
        if cursor:
            query['cursor'] = cursor
        page = get('/api/games', **query)
        found += [g for g in page['games'] if g[color + 'PlayerId'] == me and g[color + 'Version'] == version]
        cursor = page.get('nextCursor')
        if not cursor or not page['games']:
            break
    return found


def main():
    team = sys.argv[1]
    plies = int(sys.argv[2]) if len(sys.argv) > 2 else 16
    cache = sys.argv[3] if len(sys.argv) > 3 else None
    if cache and os.path.exists(cache):
        data = json.load(open(cache))
    else:
        board = get('/api/leaderboard')
        me = next(p for p in board['players'] if p['name'] == team)
        data = dict(board=board, version=me['activeVersion'],
                    games={color: listing(team, me['id'], me['activeVersion'], color) for color in ('white', 'black')})
        if cache:
            json.dump(data, open(cache, 'w'))
    rated = sorted((p for p in data['board']['players'] if p['rating'] is not None), key=lambda p: -p['rating'])
    rank = {p['id']: i + 1 for i, p in enumerate(rated)}
    name = {p['id']: p['name'] for p in rated}
    total = collections.Counter()
    short = {'white': collections.Counter(), 'black': collections.Counter()}
    by_team = collections.defaultdict(collections.Counter)
    seen = set()
    for color in ('white', 'black'):
        for g in data['games'][color]:
            if g['id'] in seen or g['result'] not in ('1-0', '0-1', '1/2-1/2'):
                continue
            seen.add(g['id'])
            other = g['blackPlayerId' if color == 'white' else 'whitePlayerId']
            outcome = 'draw' if g['result'] == '1/2-1/2' else 'win' if (g['result'] == '1-0') == (color == 'white') else 'loss'
            quick = outcome != 'draw' and g['plies'] <= plies and g['reason'] == 'King capturable'
            total[outcome] += 1
            total[color] += 1
            by_team[other]['games'] += 1
            by_team[other][outcome] += 1
            if quick:
                short[color][outcome] += 1
                by_team[other]['short ' + outcome] += 1
    n = total['win'] + total['draw'] + total['loss']
    print(f"{team} v{data['version']}: {n} listed games, {total['win']}-{total['draw']}-{total['loss']}, "
          f"{100 * (total['win'] + .5 * total['draw']) / max(1, n):.1f}%")
    for color in ('white', 'black'):
        print(f"  as {color}: {total[color]} games; king taken within {plies} plies: won {short[color]['win']}, lost {short[color]['loss']}")
    wins = short['white']['win'] + short['black']['win']
    losses = short['white']['loss'] + short['black']['loss']
    print(f"  short wins {wins} ({100 * wins / max(1, n):.1f}% of games, {100 * wins / max(1, total['win']):.1f}% of wins); "
          f"short losses {losses} ({100 * losses / max(1, n):.1f}% of games, {100 * losses / max(1, total['loss']):.1f}% of losses)")
    for label in ('short loss', 'short win'):
        rows = sorted(((rank.get(t, 999), t, c) for t, c in by_team.items() if c[label]), key=lambda row: row[0])
        print(f"  {label}es by opponent (rank, name: short of this kind / games, the team's record against it):".replace('losses', 'losses').replace('wines', 'wins'))
        for r, t, c in rows:
            print(f"    {r:3d} {name.get(t, t)[:24]:24s} {c[label]:3d} / {c['games']:3d}   {c['win']}-{c['draw']}-{c['loss']}")


if __name__ == '__main__':
    main()
