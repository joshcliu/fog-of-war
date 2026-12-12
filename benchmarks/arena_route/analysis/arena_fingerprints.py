#!/usr/bin/env python3
"""How long each top-20 team takes over its first moves, from public replays: can a bot tell its opponent apart?

  python arena_fingerprints.py OUT_DIR [PER_SIDE] [EXTRA_REPLAY_DIR ...]

The arena tells a bot nothing about its opponent, but a replay carries both clocks in every frame, and most teams
spend the same time on their first moves in every game. For every team now in the top 20 this downloads the latest
PER_SIDE (3) games of its live version with each colour against other top-20 teams (the repository's rule: replays
only when both teams are in the top 20) into OUT_DIR/<id>.json, skipping files already there or in an EXTRA dir, and
prints per team and version: games, seconds on its first and second move as White, on its first and second reply as
Black (lowest to highest), and its first moves. OUT_DIR/fingerprints.json gets the same table for the live versions.

Public API, no token, one request every 2.7 s.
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
        time.sleep(2.7)
        try:
            request = Request(BASE + path + ('?' + urlencode(query) if query else ''), headers={'User-Agent': 'arena-reader'})
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code not in (429, 503) or attempt == 5:
                raise
            time.sleep(10 * 2 ** attempt)


def spent(frames, index, side):
    """Seconds the side to move spent on the move in frames[index] (180+2: the clock gains 2 s after each move)."""
    before = frames[index - 2]['clocks'][side] if index >= 2 else 180.0
    return round(before + 2 - frames[index]['clocks'][side], 2)


def main():
    out = sys.argv[1]
    per_side = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    extra = sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    board = get('/api/leaderboard')
    ranked = sorted((p for p in board['players'] if p.get('rating') is not None), key=lambda p: -p['rating'])[:20]
    top = {p['id']: (rank, p) for rank, p in enumerate(ranked, 1)}
    have = {f[:-5]: os.path.join(d, f) for d in [*extra, out] if os.path.isdir(d) for f in os.listdir(d)
            if f.endswith('.json') and f != 'fingerprints.json'}
    for rank, p in top.values():
        for colour, other in (('white', 'black'), ('black', 'white')):
            listing = get('/api/games', **{colour: f"{p['name']} v{p['activeVersion']}", 'colors': 'fixed', 'limit': 40,
                                           'sort': 'played', 'order': 'desc'})
            taken = 0
            for g in listing.get('games', []):
                if (g.get(colour + 'PlayerId') != p['id'] or g.get(colour + 'Version') != p['activeVersion']
                        or g.get(other + 'PlayerId') not in top or g.get('result') not in ('1-0', '0-1', '1/2-1/2')):
                    continue
                if g['id'] not in have:
                    replay = get('/api/games/' + g['id'])
                    path = os.path.join(out, g['id'] + '.json')
                    json.dump(replay, open(path, 'w'))
                    have[g['id']] = path
                taken += 1
                if taken >= per_side:
                    break
            print(f"fetched {rank:2d} {p['name']} v{p['activeVersion']} {colour}: {taken}", file=sys.stderr, flush=True)
    rows = collections.defaultdict(lambda: dict(white=[], black=[]))
    for gid, path in have.items():
        g = json.load(open(path))
        frames = [f for f in g.get('frames', []) if f.get('move')]
        if len(frames) < 4:
            continue
        rows[(g['whitePlayerId'], g['whiteVersion'])]['white'].append(
            (spent(frames, 0, 0), spent(frames, 2, 0), frames[0]['move'], g['createdAt'][:10]))
        rows[(g['blackPlayerId'], g['blackVersion'])]['black'].append(
            (spent(frames, 1, 1), spent(frames, 3, 1), frames[1]['move'], frames[0]['move'], g['createdAt'][:10]))
    span = lambda v: f'{min(v):6.2f}..{max(v):6.2f}' if v else '      -       '
    table = {}
    print(f'{len(have)} replays. Seconds: lowest..highest. Live versions of the top 20 first, then older versions seen.')
    print('rank team (version)             | White n, move 1, move 2, first moves                       | Black n, reply 1, reply 2, replies to 1.d4')
    keys = sorted(rows, key=lambda k: (top.get(k[0], (99, None))[0], -k[1]))
    for pid, version in keys:
        if pid not in top:
            continue
        rank, p = top[pid]
        w, b = rows[(pid, version)]['white'], rows[(pid, version)]['black']
        firsts = collections.Counter(x[2] for x in w)
        replies = collections.Counter(x[2] for x in b if x[3] == 'd2d4')
        live = version == p['activeVersion']
        print(f"{rank:3d}{'*' if live else ' '} {p['name'][:22]:22s} v{version:<3d} | {len(w):2d} {span([x[0] for x in w])} {span([x[1] for x in w])} "
              f"{' '.join(f'{m}:{n}' for m, n in firsts.most_common(3)):24s} | {len(b):2d} {span([x[0] for x in b])} "
              f"{span([x[1] for x in b])} {' '.join(f'{m}:{n}' for m, n in replies.most_common(3))}")
        if live:
            table[p['name']] = dict(rank=rank, version=version,
                                    white=[dict(first=x[0], second=x[1], move=x[2], day=x[3]) for x in w],
                                    black=[dict(first=x[0], second=x[1], move=x[2], against=x[3], day=x[4]) for x in b])
    json.dump(dict(readAt=time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), teams=table),
              open(os.path.join(out, 'fingerprints.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
