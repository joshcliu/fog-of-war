#!/usr/bin/env python3
"""A team's arena record by how long its games last and how material stands on the way.

  python long_game_record.py FOLDER [TOP_N] [--against "TEAM,TEAM"]     (needs python-chess; arena_review.py beside it)

FOLDER as written by arena_fetch.py (meta.json and games/<id>.json). Games against teams ranked TOP_N (20)
or better that have a replay. From the fetched team's side:

  - score by game length (plies);
  - score by the material lead at plies 40, 60, 80, 100 and 140 (behind by 3 or more, within 2, ahead by 3
    or more), over the games that reach that ply;
  - its clock at the end, and its score by that clock;
  - per loss: length, lead at ply 60, final clock, how the king was lost.
"""
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_review import review  # noqa: E402


def line(label, games):
    if not games:
        return f'    {label:<26} none'
    score = sum(g['score'] for g in games) / len(games)
    wins = sum(g['score'] == 1 for g in games)
    draws = sum(g['score'] == .5 for g in games)
    return f"    {label:<26}{len(games):>4} games  {wins}-{draws}-{len(games) - wins - draws}  {100 * score:5.1f}%"


def main():
    args = sys.argv[1:]
    against = None
    if '--against' in args:
        i = args.index('--against')
        against = set(args[i + 1].split(','))
        del args[i:i + 2]
    folder = args[0]
    top = int(args[1]) if len(args) > 1 else 20
    meta = json.load(open(folder + '/meta.json'))
    games = []
    for row in meta['games']:
        path = f"{folder}/games/{row['id']}.json"
        if row['opponentRank'] is None or row['opponentRank'] > top or not os.path.exists(path):
            continue
        if against and row['opponent'] not in against:
            continue
        r = review(json.load(open(path)), row)
        r['row'] = row
        games.append(r)
    print(f"{meta['team']}: {len(games)} games with a replay against ranks up to {top}" + (f" ({', '.join(sorted(against))})" if against else ''))
    print(line('all', games))
    print('  by length in plies:')
    for low, high in ((0, 60), (60, 100), (100, 150), (150, 10 ** 6)):
        print(line(f'{low} to {high - 1}' if high < 10 ** 6 else f'{low} or more', [g for g in games if low <= g['plies'] < high]))
    for ply in (40, 60, 80, 100, 140):
        reach = [g for g in games if g['plies'] >= ply]
        print(f'  by material lead at ply {ply} ({len(reach)} games reach it):')
        print(line('behind by 3 or more', [g for g in reach if g['leads'][ply] <= -3]))
        print(line('within 2', [g for g in reach if -2 <= g['leads'][ply] <= 2]))
        print(line('ahead by 3 or more', [g for g in reach if g['leads'][ply] >= 3]))
    clocks = [g['clock'] for g in games]
    print(f"  own clock at the end: median {statistics.median(clocks):.0f} s; opponent's {statistics.median(g['their_clock'] for g in games):.0f} s")
    for low, high in ((0, 20), (20, 60), (60, 10 ** 6)):
        print(line(f'own clock {low} to {high} s' if high < 10 ** 6 else f'own clock {low} s or more', [g for g in games if low <= g['clock'] < high]))
    print('  losses:')
    for g in sorted((g for g in games if g['score'] == 0), key=lambda g: g['plies']):
        row, end = g['row'], g['end']
        lead60 = g['leads'][min(60, g['plies'])]
        how = ''
        if end and end['ours']:
            how = (('king moved' if end['king_moved'] else 'other move') + ', ' + ('attack stood' if end['attacked_before'] else 'no attack before')
                   + ', taker ' + ('seen' if end['taker_seen'] else 'unseen'))
        print(f"    {g['plies']:>4} plies as {row['color']:<5} vs {row['opponent'][:20]:<21} lead at 60 {lead60:+3d}, at the end {end.get('lead', 0) if end else 0:+3d}; clocks {g['clock']:.0f}/{g['their_clock']:.0f} s; {how}")


if __name__ == '__main__':
    main()
