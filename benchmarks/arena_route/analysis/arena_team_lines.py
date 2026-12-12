#!/usr/bin/env python3
"""What a team plays against each opponent, from saved replays: its own first moves, the score, the quick games.

  python arena_team_lines.py TEAM VERSION|all OWN_MOVES REPLAY_DIR [REPLAY_DIR ...]

For every opponent and colour: games, the team's score, games it won and lost within 17 plies (a king taken in
the opening), and its own first OWN_MOVES moves with how often each order was played and how it scored. A team
that plays the same order against one opponent in every game and another order against the next is choosing its
line by opponent. Reads saved replays only (no request).
"""
import collections
import json
import os
import sys


def main():
    team, version, own = sys.argv[1], sys.argv[2], int(sys.argv[3])
    seen, rows, quick = set(), collections.defaultdict(list), []
    for d in sys.argv[4:]:
        for f in sorted(os.listdir(d)):
            if not f.endswith('.json') or f == 'fingerprints.json' or f in seen:
                continue
            seen.add(f)
            g = json.load(open(os.path.join(d, f)))
            if not isinstance(g, dict) or 'frames' not in g:
                continue
            for colour, other in (('white', 'black'), ('black', 'white')):
                if g.get(colour) != team or (version != 'all' and str(g.get(colour + 'Version')) != version):
                    continue
                moves = [x['move'] for x in g['frames'] if x.get('move')]
                if g.get('result') not in ('1-0', '0-1', '1/2-1/2'):
                    continue
                score = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[g['result']]
                score = score if colour == 'white' else 1 - score
                mine = moves[(0 if colour == 'white' else 1)::2][:own]
                theirs = moves[(1 if colour == 'white' else 0)::2][:own]
                rows[(g.get(other), colour)].append((score, len(moves), ' '.join(mine), ' '.join(theirs)))
                if len(moves) <= 17 and score != .5:
                    quick.append((g['createdAt'][:16], 'won ' if score == 1 else 'LOST', colour, g.get(other),
                                  g.get(other + 'Version'), g.get(other + 'CurrentVersion'), ' '.join(moves)))
    total = [x for v in rows.values() for x in v]
    if not total:
        sys.exit('no game of that team and version in these folders (the name fields may differ: see a replay)')
    print(f'{team} v{version}: {len(total)} games, score {100 * sum(x[0] for x in total) / len(total):.1f}%, '
          f'won within 17 plies {sum(x[0] == 1 and x[1] <= 17 for x in total)}, lost within 17 plies '
          f'{sum(x[0] == 0 and x[1] <= 17 for x in total)}')
    for colour in ('white', 'black'):
        print(f'\nAS {colour.upper()}: opponent, games, score, quick wins, quick losses | own first {own} moves (games, score, quick wins)')
        for (opp, c), v in sorted(rows.items(), key=lambda kv: (-len(kv[1]), str(kv[0][0]))):
            if c != colour:
                continue
            orders = collections.defaultdict(list)
            for x in v:
                orders[x[2]].append(x)
            text = '; '.join(f'{o} ({len(xs)}, {100 * sum(x[0] for x in xs) / len(xs):.0f}%, {sum(x[0] == 1 and x[1] <= 17 for x in xs)})'
                             for o, xs in sorted(orders.items(), key=lambda kv: -len(kv[1])))
            print(f'  {str(opp)[:20]:20s} {len(v):3d} {100 * sum(x[0] for x in v) / len(v):5.1f}% '
                  f'{sum(x[0] == 1 and x[1] <= 17 for x in v):2d} {sum(x[0] == 0 and x[1] <= 17 for x in v):2d} | {text}')
    print('\nGames decided within 17 plies: time, result, colour, opponent (version played, version live now), moves')
    for q in sorted(quick):
        print(f'  {q[0]} {q[1]} as {q[2]:5s} {str(q[3])[:18]:18s} v{q[4]} (live v{q[5]}) | {q[6]}')


if __name__ == '__main__':
    main()
