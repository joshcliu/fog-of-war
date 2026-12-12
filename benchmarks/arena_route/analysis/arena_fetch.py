#!/usr/bin/env python3
"""Download a team's public arena replays against the teams currently ranked in the top N.

  python arena_fetch.py TEAM OUT_DIR TOP_N VERSION [VERSION ...]

Uses the arena's public API (no token), about one request every 2.5 s. Writes OUT_DIR/meta.json (the
leaderboard and, per version, the list of games with colour, opponent and result) and one
OUT_DIR/games/<id>.json per game against a team ranked TOP_N or better; games already there are kept.
The repository's rule is to download replays only when both teams are in the top 20, so TOP_N may not
exceed 20 and the team itself must be in the top 20.
"""
import json
import os
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = 'https://6s890.lids.mit.edu'


def get(path, raw=False, **query):
    for attempt in range(6):
        time.sleep(2.5)
        try:
            with urlopen(BASE + path + ('?' + urlencode(query) if query else ''), timeout=30) as response:
                data = response.read()
                return data if raw else json.loads(data)
        except HTTPError as error:
            if error.code not in (429, 503) or attempt == 5:
                raise
            time.sleep(max(5 * 2 ** attempt, float(error.headers.get('Retry-After', 0) or 0)))


def main():
    team, out, top = sys.argv[1], sys.argv[2], int(sys.argv[3])
    versions = [int(x) for x in sys.argv[4:]]
    if top > 20:
        raise SystemExit('replays are downloaded only for games between top-20 teams')
    os.makedirs(out + '/games', exist_ok=True)
    board = get('/api/leaderboard')
    rated = sorted((p for p in board['players'] if p['rating'] is not None), key=lambda p: -p['rating'])
    rank = {p['id']: i + 1 for i, p in enumerate(rated)}
    me = next(p for p in rated if p['name'] == team)
    if rank[me['id']] > 20:
        raise SystemExit(f'{team} is ranked {rank[me["id"]]}: outside the top 20')
    meta = dict(team=team, rank=rank[me['id']], rating=me['rating'], fetchedAt=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                leaderboard=[dict(rank=rank[p['id']], name=p['name'], id=p['id'], rating=p['rating'], version=p['activeVersion']) for p in rated[:30]], games=[])
    wanted = []
    for version in versions:
        for color in ('white', 'black'):
            page = get('/api/games', **{color: f'{team} v{version}', 'colors': 'fixed', 'limit': 100, 'sort': 'played', 'order': 'desc'})
            for g in page['games']:
                if g[color + 'PlayerId'] != me['id'] or g[color + 'Version'] != version:
                    continue
                other = 'black' if color == 'white' else 'white'
                opponent = g[other + 'PlayerId']
                row = dict(id=g['id'], version=version, color=color, opponent=g[other], opponentVersion=g[other + 'Version'], opponentRank=rank.get(opponent, 999),
                           result=g['result'], reason=g['reason'], plies=g['plies'], createdAt=g['createdAt'])
                meta['games'].append(row)
                if row['opponentRank'] <= top:
                    wanted.append(g['id'])
    json.dump(meta, open(out + '/meta.json', 'w'), indent=1)
    print(f"{team}: rank {meta['rank']}, {len(meta['games'])} games listed, {len(wanted)} against the top {top}", flush=True)
    for game_id in wanted:
        path = f'{out}/games/{game_id}.json'
        if os.path.exists(path):
            continue
        open(path, 'wb').write(get('/api/games/' + game_id, raw=True))
    print(len(os.listdir(out + '/games')), 'replays in', out + '/games')


if __name__ == '__main__':
    main()
