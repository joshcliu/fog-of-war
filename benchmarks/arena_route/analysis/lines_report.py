#!/usr/bin/env python3
"""What the opening lines did in a study: per arm and line, how often the game ended at once.

  python lines_report.py [--games] RUN[:ARM,ARM] [RUN...]

Reads rows.jsonl, the candidate's metrics (openingLine, decisionSource "line") and the saved games. A short win
is a game the candidate won within 16 plies; a short loss one it lost within 16. Per arm and colour and line:
games, score, short wins, short losses, the score of the other games, scripted moves a game. With --games,
one line per game with its first twelve moves.
"""
import collections
import gzip
import json
import os
import sys


def main():
    args = sys.argv[1:]
    listing = '--games' in args
    args = [a for a in args if a != '--games']
    table = collections.defaultdict(lambda: collections.defaultdict(float))
    for spec in args:
        run, _, arms = spec.partition(':')
        arms = set(arms.split(',')) if arms else None
        for text in open(os.path.join(run, 'rows.jsonl')):
            row = json.loads(text)
            if arms and row['arm'] not in arms:
                continue
            stem = f'{row["arm"]}-{row["pair"]:03d}-{row["color"]}'
            path = os.path.join(run, 'metrics', stem + '.candidate.jsonl')
            metrics = [json.loads(x) for x in open(path) if x.strip()] if os.path.exists(path) else []
            line = next((m['openingLine'] for m in metrics if m.get('openingLine')), '-')
            scripted = [m['move'] for m in metrics if m.get('decisionSource') == 'line']
            short = row['plies'] <= 16 and row['reason'] == 'King capturable'
            for key in ((row['arm'], row['color'], line), (row['arm'], 'both', 'all')):
                cell = table[key]
                cell['games'] += 1
                cell['points'] += row['points']
                cell['scripted'] += len(scripted)
                cell['shortWins'] += short and row['points'] == 1
                cell['shortLosses'] += short and row['points'] == 0
                if not short:
                    cell['restGames'] += 1
                    cell['restPoints'] += row['points']
            if listing:
                moves = []
                game = os.path.join(run, 'games', stem + '.json.gz')
                if os.path.exists(game):
                    moves = [f.get('move') for f in json.load(gzip.open(game, 'rt'))['frames'] if f.get('move')][:12]
                print(f'{row["arm"]} {row["pair"]:3d} {row["color"]:5s} {row["points"]:3} {row["plies"]:4d} {row["reason"]:22s} line {line:3s} scripted {len(scripted)} '
                      f'{"FAIL " + str(row.get("failure")) if row.get("failure") else ""}| {" ".join(moves)}')
    print('arm    colour line  games  score  short wins  short losses  other games: n, score  scripted moves a game')
    for (arm, colour, line), c in sorted(table.items()):
        n = int(c['games'])
        rest = int(c['restGames'])
        print(f'{arm:6s} {colour:6s} {line:4s} {n:6d} {100 * c["points"] / n:5.1f}%  {int(c["shortWins"]):4d} ({100 * c["shortWins"] / n:4.1f}%)  {int(c["shortLosses"]):4d} ({100 * c["shortLosses"] / n:4.1f}%)'
              f'   {rest:5d} {100 * c["restPoints"] / rest if rest else 0:5.1f}%   {c["scripted"] / n:4.1f}')


if __name__ == '__main__':
    main()
