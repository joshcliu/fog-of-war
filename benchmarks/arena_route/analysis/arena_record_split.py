#!/usr/bin/env python3
"""Two versions of a team in the arena by colour and by the opponent's current rank, from saved records.

  python arena_record_split.py NEW OLD CACHE.json [CACHE.json ...]

Each CACHE.json is a file written by arena_record.py (TEAM NEW OLD CACHE.json). Games are merged by id, so
records saved at different times add up; ranks are those of the first file's leaderboard. Prints both
versions by colour and rank band, and the statistic of the rule registered on 2026-12-07 for choosing between
a build with scripted opening lines and its twin without: NEW's games of one colour against ranks 1 to 25
beside what OLD's rates by band (top 5, 6 to 12, 13 to 25) give on the same schedule. No network.
"""
import json
import sys

BANDS = (('top 5', 1, 5), ('6-12', 6, 12), ('13-25', 13, 25), ('26+', 26, 999))


def main():
    new, old, files = sys.argv[1], sys.argv[2], sys.argv[3:]
    first = json.load(open(files[0]))
    rated = sorted((p for p in first['board']['players'] if p['rating'] is not None), key=lambda p: -p['rating'])
    rank = {p['name']: i + 1 for i, p in enumerate(rated)}
    print('leaderboard:', ', '.join(f"{i + 1} {p['name']} {p['rating']:.0f}" for i, p in enumerate(rated[:8])))
    games = {new: {}, old: {}}
    for name in files:
        data = json.load(open(name))
        for version in games:
            for colour, game in data.get('games', {}).get(version, []):
                games[version][game['id']] = (colour, game)
    rows = {}
    for version in games:
        out = []
        for colour, game in games[version].values():
            other = game['black'] if colour == 'white' else game['white']
            result = game['result']
            points = 0.5 if result == '1/2-1/2' else (1.0 if (result == '1-0') == (colour == 'white') else 0.0)
            if other in rank:
                out.append((colour, rank[other], points, game['createdAt']))
        rows[version] = out
        print(f"v{version}: {len(out)} games, {100 * sum(o[2] for o in out) / len(out):.1f}%, "
              f"{min(o[3] for o in out)[:16]} to {max(o[3] for o in out)[:16]}")
    for colour in ('white', 'black'):
        for version in (new, old):
            line = f'v{version} {colour:5s}'
            for label, low, high in BANDS:
                v = [o[2] for o in rows[version] if o[0] == colour and low <= o[1] <= high]
                line += f'   {label}: {100 * sum(v) / len(v):5.1f}% of {len(v):3d}' if v else f'   {label}: none'
            print(line)
        got = expected = count = 0
        for label, low, high in BANDS[:3]:
            x = [o[2] for o in rows[new] if o[0] == colour and low <= o[1] <= high]
            y = [o[2] for o in rows[old] if o[0] == colour and low <= o[1] <= high]
            if x and y:
                got += sum(x)
                expected += len(x) * sum(y) / len(y)
                count += len(x)
        print(f"   v{new} as {colour} against ranks 1-25: {100 * got / count:.1f}% of {count}; v{old}'s rates by band give "
              f'{100 * expected / count:.1f}%; difference {100 * (got - expected) / count:+.1f}')


if __name__ == '__main__':
    main()
