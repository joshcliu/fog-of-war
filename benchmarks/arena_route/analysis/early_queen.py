#!/usr/bin/env python3
"""Games in which the candidate's queen left the board early, from a study's saved games.

  python early_queen.py RUN[:ARM,ARM] [PLIES]

For each arm and colour: games; games in which the candidate's queen was gone after PLIES plies (default 16)
or at the end of a shorter game; of those, the games in which the opponent's queen was still there (a queen
lost, not traded); the score of each group. One line per game with a queen lost, with its first moves.
A scripted move is read for the king's risk only, so a line that walks the queen into an attack shows here
and nowhere else.
"""
import collections
import gzip
import json
import os
import sys


def main():
    run, _, arms = sys.argv[1].partition(':')
    arms = set(arms.split(',')) if arms else None
    plies = int(sys.argv[2]) if len(sys.argv) > 2 else 16
    table = collections.defaultdict(lambda: collections.defaultdict(float))
    listing = []
    for text in open(os.path.join(run, 'rows.jsonl')):
        row = json.loads(text)
        if arms and row['arm'] not in arms:
            continue
        stem = f'{row["arm"]}-{row["pair"]:03d}-{row["color"]}'
        try:
            frames = json.load(gzip.open(os.path.join(run, 'games', stem + '.json.gz')))['frames']
        except (FileNotFoundError, OSError, ValueError):
            continue
        board = frames[min(plies, len(frames) - 1)]['board']
        mine, theirs = ('Q', 'q') if row['color'] == 'white' else ('q', 'Q')
        key = (row['arm'], row['color'])
        t = table[key]
        t['games'] += 1
        t['points'] += row['points']
        if mine not in board:
            kind = 'lost' if theirs in board else 'traded'
            t[kind] += 1
            t[kind + ' points'] += row['points']
            if kind == 'lost':
                moves = ' '.join(str(f.get('move')) for f in frames[1:plies + 1])
                listing.append(f'  {row["arm"]:4s} {row["pair"]:3d} {row["color"]:5s} {row["points"]:3.1f} {row["plies"]:4d} {row["reason"]:22s} | {moves}')
    print(f'{run}: candidate queen gone after {plies} plies')
    print('  arm   colour games  score   queen lost (score)   queen traded (score)')
    for (arm, color), t in sorted(table.items()):
        def part(kind):
            n = t[kind]
            return f'{int(n):3d} ({100 * t[kind + " points"] / n:5.1f}%)' if n else '  0         '
        print(f'  {arm:5s} {color:5s} {int(t["games"]):5d} {100 * t["points"] / t["games"]:5.1f}%   {part("lost")}        {part("traded")}')
    print('\n'.join(listing))


if __name__ == '__main__':
    main()
