#!/usr/bin/env python3
"""Opening holes of the top-20 teams' live versions: the games each one lost its king in within a few plies.

  python arena_holes.py OUT_DIR [PLIES [PER_SIDE [EXTRA_REPLAY_DIR ...]]]

For every team now in the top 20 and each colour, the public list of its live version's last 100 games gives how
many it lost by king capture within PLIES plies (default 17) and to whom. The latest PER_SIDE (4) of those losses
against other top-20 teams are downloaded once to OUT_DIR/<id>.json (the repository's rule: replays only when both
teams are in the top 20; files already in OUT_DIR or an EXTRA dir are reused) and printed grouped by the full move
order, so that an order a team loses to again and again stands out: a bot that answers the same moves the same way
every game can be beaten by replaying them. OUT_DIR/holes.json keeps the table.

Public API, no token, one request every 2.7 s.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_fingerprints import get  # noqa: E402


def main():
    out = sys.argv[1]
    plies = int(sys.argv[2]) if len(sys.argv) > 2 else 17
    per_side = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    os.makedirs(out, exist_ok=True)
    have = {f[:-5]: os.path.join(d, f) for d in [*sys.argv[4:], out] if os.path.isdir(d) for f in os.listdir(d)
            if f.endswith('.json') and f not in ('fingerprints.json', 'holes.json')}
    board = get('/api/leaderboard')
    ranked = sorted((p for p in board['players'] if p.get('rating') is not None), key=lambda p: -p['rating'])[:20]
    top = {p['id']: (rank, p) for rank, p in enumerate(ranked, 1)}
    table = []
    for rank, p in top.values():
        for colour, other in (('white', 'black'), ('black', 'white')):
            lost = '0-1' if colour == 'white' else '1-0'
            listing = get('/api/games', **{colour: f"{p['name']} v{p['activeVersion']}", 'colors': 'fixed', 'limit': 100,
                                           'sort': 'played', 'order': 'desc'})
            games = [g for g in listing.get('games', []) if g.get(colour + 'PlayerId') == p['id']
                     and g.get(colour + 'Version') == p['activeVersion'] and g.get('result') in ('1-0', '0-1', '1/2-1/2')]
            quick = [g for g in games if g['result'] == lost and g.get('reason') == 'King capturable' and g.get('plies', 999) <= plies]
            winners = collections.Counter(g[other] for g in quick)
            orders = collections.defaultdict(list)
            for g in [g for g in quick if g.get(other + 'PlayerId') in top][:per_side]:
                if g['id'] not in have:
                    path = os.path.join(out, g['id'] + '.json')
                    json.dump(get('/api/games/' + g['id']), open(path, 'w'))
                    have[g['id']] = path
                replay = json.load(open(have[g['id']]))
                orders[' '.join(x['move'] for x in replay['frames'] if x.get('move'))].append((g['createdAt'][:16], g[other]))
            row = dict(rank=rank, team=p['name'], version=p['activeVersion'], colour=colour, games=len(games),
                       first=games[-1]['createdAt'][:16] if games else None, quick=len(quick), winners=dict(winners),
                       orders={k: v for k, v in orders.items()})
            table.append(row)
            print(f"{rank:2d} {p['name'][:20]:20s} v{p['activeVersion']:<3d} as {colour}: {len(games):3d} games"
                  f"{' since ' + row['first'] if games else ''}, king lost within {plies} plies in {len(quick)}"
                  + (': ' + ', '.join(f'{k} {v}' for k, v in winners.most_common()) if quick else ''), flush=True)
            for order, who in sorted(orders.items(), key=lambda kv: -len(kv[1])):
                print(f"       {len(who)}x {order}   [{'; '.join(f'{t} {w}' for t, w in who)}]", flush=True)
    json.dump(table, open(os.path.join(out, 'holes.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
