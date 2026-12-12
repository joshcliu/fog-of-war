#!/usr/bin/env python3
"""The arena-side bar for one team's live version, from its public games.

  python arena_bar.py fetch TEAM OUT_DIR [VERSION [PER_COLOUR]]
  python arena_bar.py read OUT_DIR [OUT_DIR ...]

fetch lists the team's PER_COLOUR (100) latest games with each colour at VERSION (default: the version
it has live) and downloads the replays of those against teams now ranked 20 or better, to
OUT_DIR/games/<id>.json (the repository's rule: replays only when both teams are in the top 20; the team
itself must be in the top 20). OUT_DIR/meta.json keeps the list. Public API, no token, one request about
every 2.5 s; replays already there are kept, so the same folder can be refreshed as games come in.

read prints, per folder: the record by the opponent's rank band and colour, and from the replays against
the top 20 the numbers the Greek Gift goal is read by: the share of games ahead and behind by 3 or more
points of material at plies 60 and 80, the score from within 2 points at ply 60, and the first moves by
colour (a new version is read by its first moves before its score).
Reference values on 2026-12-09: Fogitos v12 (rc9) behind by 3 or more at ply 80 in 28% of games and
52% from level at ply 60; Greek Gift v37 5% and 68%.
"""
import collections
import json
import os
import sys

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def points(row):
    if row['result'] == '1/2-1/2':
        return 0.5
    return float((row['result'] == '1-0') == (row['color'] == 'white'))


def lead(board, white):
    placement = board.split()[0]
    w = sum(VALUE[c.lower()] for c in placement if c.isupper())
    b = sum(VALUE[c] for c in placement if c.islower())
    return (w - b) if white else (b - w)


def fetch(team_name, out, version=None, per_colour=100):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from arena_fetch import get
    os.makedirs(out + '/games', exist_ok=True)
    board = get('/api/leaderboard')
    rated = sorted((p for p in board['players'] if p['rating'] is not None), key=lambda p: -p['rating'])
    rank = {p['id']: i + 1 for i, p in enumerate(rated)}
    team = next(p for p in rated if p['name'] == team_name)
    if rank[team['id']] > 20:
        raise SystemExit('replays are downloaded only when both teams are in the top 20')
    version = team['activeVersion'] if version is None else int(version)
    rows = []
    for colour in ('white', 'black'):
        other = 'black' if colour == 'white' else 'white'
        page = get('/api/games', **{colour: f"{team['name']} v{version}", 'colors': 'fixed', 'limit': per_colour, 'sort': 'played', 'order': 'desc'})
        for g in page['games']:
            if g[colour + 'PlayerId'] != team['id'] or g[colour + 'Version'] != version:
                continue
            rows.append(dict(id=g['id'], color=colour, version=version, opponent=g[other], opponentVersion=g[other + 'Version'],
                             opponentRank=rank.get(g[other + 'PlayerId']), result=g['result'], reason=g['reason'], plies=g['plies'],
                             createdAt=g['createdAt']))
    meta = dict(team=team['name'], version=version, rank=rank[team['id']], rating=team['rating'], fetchedAt=board.get('generatedAt', ''),
                leaderboard=len(rated), games=sorted(rows, key=lambda r: r['createdAt']))
    json.dump(meta, open(out + '/meta.json', 'w'), indent=1)
    wanted = [r for r in meta['games'] if r['opponentRank'] and r['opponentRank'] <= 20]
    for row in wanted:
        path = f"{out}/games/{row['id']}.json"
        if os.path.exists(path):
            continue
        data = get('/api/games/' + row['id'], raw=True)
        with open(path + '.part', 'wb') as handle:
            handle.write(data)
        os.replace(path + '.part', path)
    print(f"{team['name']} v{version}: {len(rows)} games listed, {len(wanted)} against the top 20, {len(os.listdir(out + '/games'))} replays in {out}/games")


def read(folder):
    meta = json.load(open(folder + '/meta.json'))
    rows = meta['games']
    print(f"{meta['team']} v{rows[0]['version'] if rows else '?'}: {len(rows)} games listed, fetched {meta.get('fetchedAt', '')}, rank {meta.get('rank')} at {meta.get('rating', 0):.0f}")
    cell = collections.defaultdict(list)
    for r in rows:
        k = r['opponentRank'] or 999
        band = '1-7' if k <= 7 else '8-20' if k <= 20 else '21-40' if k <= 40 else '41+'
        cell[(band, r['color'])].append(points(r))
    for band in ('1-7', '8-20', '21-40', '41+'):
        both = cell[(band, 'white')] + cell[(band, 'black')]
        if both:
            print(f"  ranks {band:<6} {len(both):>3} games {100 * sum(both) / len(both):5.1f}%" + ''.join(
                f"   {c} {100 * sum(v) / len(v):5.1f}% of {len(v)}" for c in ('white', 'black') for v in [cell[(band, c)]] if v))
    for label, keep in (('top 20', lambda k: k <= 20), ('top 7', lambda k: k <= 7)):
        at = {60: [], 80: []}
        first = collections.defaultdict(list)
        games = 0
        for r in rows:
            path = f"{folder}/games/{r['id']}.json"
            if not r['opponentRank'] or not keep(r['opponentRank']) or not os.path.exists(path):
                continue
            frames = json.load(open(path))['frames']
            if isinstance(frames, str):
                frames = json.loads(frames)
            games += 1
            white = r['color'] == 'white'
            for ply in at:
                if len(frames) > ply:
                    at[ply].append((lead(frames[ply]['board'], white), points(r)))
            own = [frames[i]['move'] for i in range(1, len(frames)) if (i % 2 == 1) == white]
            if own:
                first[(r['color'], own[0])].append(points(r))
        if not games:
            continue
        print(f"  replays against the {label}: {games}")
        for ply, v in at.items():
            if v:
                ahead = [p for d, p in v if d >= 3]
                behind = [p for d, p in v if d <= -3]
                level = [p for d, p in v if abs(d) <= 2]
                print(f"    ply {ply} ({len(v)} games reached it): ahead by 3+ {100 * len(ahead) / len(v):4.1f}%, behind by 3+ {100 * len(behind) / len(v):4.1f}%, "
                      f"within 2 {100 * len(level) / len(v):4.1f}% and from there {100 * sum(level) / max(1, len(level)):4.1f}% of {len(level)}")
        for (colour, move), v in sorted(first.items(), key=lambda kv: (kv[0][0], -len(kv[1]))):
            print(f"    first move as {colour}: {move} {len(v)} games {100 * sum(v) / len(v):5.1f}%")


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == 'fetch':
        return fetch(sys.argv[2], sys.argv[3], *(sys.argv[4:6]))
    if len(sys.argv) >= 3 and sys.argv[1] == 'read':
        for folder in sys.argv[2:]:
            read(folder)
        return
    raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
