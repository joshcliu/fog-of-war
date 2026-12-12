#!/usr/bin/env python3
"""Download the current top teams' public arena replays against each other, for refitting the move model.

  python arena_fetch_field.py OUT_DIR [TOP_N [PER_COLOUR]]
  python arena_fetch_field.py OUT_DIR --pack GAMES.jsonl.gz

For each team now ranked TOP_N (20) or better, at the version it has live: its PER_COLOUR (100) latest
games as White and as Black; those against another team ranked TOP_N or better are downloaded once each
to OUT_DIR/games/<id>.json, best-ranked teams first (the repository's rule: replays only when both teams
are in the top 20). OUT_DIR/meta.json keeps the leaderboard and the list. Public API, no token, about one
request every 2.5 s; games already there are kept, so an interrupted run can be repeated.

--pack writes the downloaded games as one JSON line each in the form of the saved game sets (key, moves,
frames, players with name, version and rank, result, reason, createdAt), which move_policy/prepare_data.py,
book_build and belief_events.py read.
"""
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_fetch import get  # noqa: E402


def pack(out, target):
    meta = json.load(open(out + '/meta.json'))
    count = 0
    with gzip.open(target, 'wt') as handle:
        for row in meta['games']:
            path = f"{out}/games/{row['id']}.json"
            if not os.path.exists(path):
                continue
            game = json.load(open(path))
            frames = game['frames']
            if isinstance(frames, str):
                frames = json.loads(frames)
            players = {side: dict(name=row[side], version=row[side + 'Version'], rank=row[side + 'Rank']) for side in ('white', 'black')}
            handle.write(json.dumps(dict(key=row['id'], id=row['id'], moves=[f['move'] for f in frames[1:]], frames=frames, players=players,
                                         result=row['result'], reason=row['reason'], createdAt=row['createdAt'])) + '\n')
            count += 1
    print(count, 'games written to', target)


def main():
    out = sys.argv[1]
    if len(sys.argv) > 3 and sys.argv[2] == '--pack':
        return pack(out, sys.argv[3])
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    per_colour = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    if top > 20:
        raise SystemExit('replays are downloaded only for games between top-20 teams')
    os.makedirs(out + '/games', exist_ok=True)
    board = get('/api/leaderboard')
    rated = sorted((p for p in board['players'] if p['rating'] is not None), key=lambda p: -p['rating'])
    rank = {p['id']: i + 1 for i, p in enumerate(rated)}
    listed = {}
    for team in rated[:top]:
        for colour in ('white', 'black'):
            page = get('/api/games', **{colour: f"{team['name']} v{team['activeVersion']}", 'colors': 'fixed', 'limit': per_colour, 'sort': 'played', 'order': 'desc'})
            for g in page['games']:
                if g[colour + 'PlayerId'] != team['id'] or g[colour + 'Version'] != team['activeVersion']:
                    continue
                if rank.get(g['whitePlayerId'], 999) > top or rank.get(g['blackPlayerId'], 999) > top or g['id'] in listed:
                    continue
                listed[g['id']] = dict(id=g['id'], white=g['white'], black=g['black'], whiteVersion=g['whiteVersion'], blackVersion=g['blackVersion'],
                                       whiteRank=rank[g['whitePlayerId']], blackRank=rank[g['blackPlayerId']], result=g['result'], reason=g['reason'],
                                       plies=g['plies'], createdAt=g['createdAt'])
        print(f"{rank[team['id']]:2d} {team['name']} v{team['activeVersion']}: {len(listed)} games listed so far", flush=True)
    meta = dict(fetchedAt=board.get('generatedAt', ''), top=top,
                leaderboard=[dict(rank=rank[p['id']], name=p['name'], id=p['id'], rating=p['rating'], version=p['activeVersion']) for p in rated[:30]],
                games=sorted(listed.values(), key=lambda g: (min(g['whiteRank'], g['blackRank']), g['createdAt'])))
    json.dump(meta, open(out + '/meta.json', 'w'), indent=1)
    for number, row in enumerate(meta['games']):
        path = f"{out}/games/{row['id']}.json"
        if os.path.exists(path):
            continue
        data = get('/api/games/' + row['id'], raw=True)
        with open(path + '.part', 'wb') as handle:
            handle.write(data)
        os.replace(path + '.part', path)
        if number % 50 == 0:
            print(f"{number} of {len(meta['games'])} checked", flush=True)
    print(len(os.listdir(out + '/games')), 'replays in', out + '/games')


if __name__ == '__main__':
    main()
