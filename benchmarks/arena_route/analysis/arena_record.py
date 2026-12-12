#!/usr/bin/env python3
"""A team's arena record for two of its versions, adjusted for who each one met.

Reads the arena's public API (no token). For each version: wins, draws and losses, the score by the
opponents' current rank, and a performance rating: the rating at which the Elo expectation against the
opponents it actually met (at their current ratings) equals the points it scored. The versions meet
different opponents, so the performance ratings are the fair comparison; the interval is a bootstrap
over games.

  python arena_record.py TEAM NEW_VERSION OLD_VERSION [CACHE.json]

With CACHE.json the downloaded lists are saved there (and reused if the file exists).
"""
import json
import os
import random
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = 'https://6s890.lids.mit.edu'
BANDS = (('top 5', 1, 5), ('rank 6-12', 6, 12), ('rank 13-25', 13, 25), ('below 25', 26, 999))


def get(path, **query):
    for attempt in range(6):
        time.sleep(2.5)
        try:
            with urlopen(BASE + path + ('?' + urlencode(query) if query else ''), timeout=30) as response:
                return json.load(response)
        except HTTPError as error:              # the server answers 503 when asked too often
            if error.code not in (429, 503) or attempt == 5:
                raise
            time.sleep(max(5 * 2 ** attempt, float(error.headers.get('Retry-After', 0) or 0)))


def performance(games):
    """Rating at which the expected points against these opponents equal the points scored."""
    points = sum(score for _, score in games)
    if not games or points <= 0 or points >= len(games):
        return float('nan')
    low, high = 0., 4000.
    for _ in range(60):
        middle = (low + high) / 2
        expected = sum(1 / (1 + 10 ** ((rating - middle) / 400)) for rating, _ in games)
        low, high = (middle, high) if expected < points else (low, middle)
    return (low + high) / 2


def main():
    team, versions = sys.argv[1], [int(sys.argv[2]), int(sys.argv[3])]
    cache = sys.argv[4] if len(sys.argv) > 4 else None
    if cache and os.path.exists(cache):
        data = json.load(open(cache))
    else:
        board = get('/api/leaderboard')
        me = next(p for p in board['players'] if p['name'] == team)
        data = dict(board=board, games={})
        for version in versions:
            found = []
            for color in ('white', 'black'):
                page = get('/api/games', **{color: f'{team} v{version}', 'colors': 'fixed', 'limit': 100, 'sort': 'played', 'order': 'desc'})
                found += [(color, g) for g in page['games'] if g[color + 'PlayerId'] == me['id'] and g[color + 'Version'] == version]
            data['games'][str(version)] = found
        if cache:
            json.dump(data, open(cache, 'w'))
    rated = sorted((p for p in data['board']['players'] if p['rating'] is not None), key=lambda p: -p['rating'])
    rank = {p['id']: i + 1 for i, p in enumerate(rated)}
    rating = {p['id']: p['rating'] for p in rated}
    me = next(p for p in rated if p['name'] == team)
    print(f"{team}: rating {me['rating']:.0f}, rank {rank[me['id']]} of {len(rated)}, live version {me['activeVersion']}; rank 5 is at {rated[4]['rating']:.0f}")
    result = {}
    for version in versions:
        games = []
        for color, g in data['games'][str(version)]:
            other = g['blackPlayerId' if color == 'white' else 'whitePlayerId']
            score = .5 if g['result'] == '1/2-1/2' else float((g['result'] == '1-0') == (color == 'white'))
            if other in rating:
                games.append((rating[other], score, rank[other]))
        n = len(games)
        if not n:
            print(f'v{version}: no games')
            continue
        points = sum(s for _, s, _ in games)
        wins, draws = sum(s == 1 for _, s, _ in games), sum(s == .5 for _, s, _ in games)
        rng = random.Random(version)
        draws_perf = sorted(p for p in (performance([(r, s) for r, s, _ in rng.choices(games, k=n)]) for _ in range(2000)) if p == p)
        perf = performance([(r, s) for r, s, _ in games])
        low, high = (draws_perf[int(.025 * len(draws_perf))], draws_perf[int(.975 * len(draws_perf))]) if draws_perf else (float('nan'),) * 2
        result[version] = (perf, low, high, n)
        print(f'v{version}: {wins}-{draws}-{n - wins - draws} over {n} games, {100 * points / n:.1f}%; opponents average {sum(r for r, _, _ in games) / n:.0f}; '
              f'performance rating {perf:.0f} [{low:.0f}, {high:.0f}]')
        for name, first, last in BANDS:
            sub = [s for _, s, k in games if first <= k <= last]
            if sub:
                print(f'    {name:11s} {sum(x == 1 for x in sub)}-{sum(x == .5 for x in sub)}-{sum(x == 0 for x in sub)}  {100 * sum(sub) / len(sub):.0f}% of {len(sub)}')
    if len(result) == 2:
        new, old = (result[v] for v in versions)
        print(f'v{versions[0]} minus v{versions[1]} in performance rating: {new[0] - old[0]:+.0f} (intervals [{new[1]:.0f}, {new[2]:.0f}] and [{old[1]:.0f}, {old[2]:.0f}])')


if __name__ == '__main__':
    main()
