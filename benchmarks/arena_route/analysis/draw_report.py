#!/usr/bin/env python3
"""Drawn games: how many, how they end, and who was ahead. From saved replays or a study's games.

  python draw_report.py TEAM VERSIONS REPLAY_DIR [REPLAY_DIR ...]

TEAM is a team name in arena replays or an arm name in a study's games/ folder (then VERSIONS is None).

1. Every team with 10 games or more: games, wins, draws, losses, share drawn, and the reasons of its draws.
2. TEAM's drawn games (the listed VERSIONS), from the true board of the last frame:
     material   TEAM's men minus the opponent's (pawn 1, knight and bishop 3, rook 5, queen 9), in bands
     bare       neither side has a pawn, a rook or a queen left (nothing to win with)
     shuffle    plies at the end without a capture or a pawn move
     moves      which of the two sides came back to a square it had just left more often in the last 12 plies
   and the same material bands for TEAM's won and lost games, to show what a lead is usually worth.
3. TEAM's drawn games in which it was three points or more ahead: the men on each side at the end, the plies.

Reads saved files only (no request).
"""
import collections
import gzip
import json
import os
import sys

WORTH = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
BANDS = [('behind 3 or more', -99, -3), ('behind 1-2', -2, -1), ('level', 0, 0), ('ahead 1-2', 1, 2),
         ('ahead 3-4', 3, 4), ('ahead 5 or more', 5, 99)]


def games_in(dirs):
    seen = set()
    for d in dirs:
        for f in sorted(os.listdir(d)):
            if f.startswith('.') or f in seen or f in ('fingerprints.json', 'holes.json') or f.endswith('.row.json'):
                continue
            if f.endswith('.json.gz'):
                g = json.load(gzip.open(os.path.join(d, f), 'rt'))
            elif f.endswith('.json'):
                g = json.load(open(os.path.join(d, f)))
            else:
                continue
            seen.add(f)
            if isinstance(g, dict) and 'frames' in g and g.get('result') in ('1-0', '0-1', '1/2-1/2'):
                yield f, g


def material(board):
    white = sum(WORTH[c.lower()] for c in board if c.isupper())
    black = sum(WORTH[c] for c in board if c.islower())
    return white, black


def men(board, white):
    letters = sorted((c for c in board if c != '-' and c.isupper() == white and c.lower() != 'k'),
                     key=lambda c: -WORTH[c.lower()])
    return ''.join(letters).upper() or '-'


def shuffle_length(frames):
    def key(board):
        return (sum(c != '-' for c in board), tuple(i for i, c in enumerate(board) if c in 'pP'))
    last = key(frames[-1]['board'])
    n = 0
    for fr in reversed(frames[:-1]):
        if key(fr['board']) != last:
            break
        n += 1
    return n


def returns(frames, start):
    """Moves in the last 12 plies by the side that moves at frames[start::2] that undo that side's previous move."""
    moves = [fr.get('move') for fr in frames[1:]]          # moves[k] led to frames[k + 1]; mover: white when k is even
    mine = [m for k, m in enumerate(moves) if k % 2 == start and m][-6:]
    return sum(1 for a, b in zip(mine, mine[1:]) if a and b and a[:2] == b[2:4] and a[2:4] == b[:2])


def main():
    team, versions = sys.argv[1], set(sys.argv[2].split(','))
    record = collections.defaultdict(collections.Counter)
    reasons = collections.defaultdict(collections.Counter)
    bands = {kind: collections.Counter() for kind in ('won', 'drawn', 'lost')}
    drawn, ahead = [], []
    for name, g in games_in(sys.argv[3:]):
        frames = g['frames']
        result = g['result']
        for colour, other in (('white', 'black'), ('black', 'white')):
            who = g[colour]
            outcome = 'drawn' if result == '1/2-1/2' else ('won' if (result == '1-0') == (colour == 'white') else 'lost')
            record[who][outcome] += 1
            if outcome == 'drawn':
                reasons[who][g.get('reason') or g.get('termination') or '?'] += 1
            if who != team or str(g.get(colour + 'Version')) not in versions:
                continue
            board = frames[-1]['board']
            white, black = material(board)
            diff = white - black if colour == 'white' else black - white
            bands[outcome][next(label for label, lo, hi in BANDS if lo <= diff <= hi)] += 1
            if outcome != 'drawn':
                continue
            bare = not any(c in 'pPrRqQ' for c in board)
            us, them = (0, 1) if colour == 'white' else (1, 0)
            row = dict(name=name, diff=diff, bare=bare, shuffle=shuffle_length(frames), plies=len(frames) - 1,
                       ours=returns(frames, us), theirs=returns(frames, them), mine=men(board, colour == 'white'),
                       yours=men(board, colour != 'white'), other=g[other], reason=g.get('reason') or '?')
            drawn.append(row)
            if diff >= 3:
                ahead.append(row)

    print('1. Every team in these folders (10 games or more)')
    print('  team                   games   won drawn  lost  drawn%  reasons of the draws')
    for who, c in sorted(record.items(), key=lambda kv: -sum(kv[1].values())):
        n = sum(c.values())
        if n >= 10:
            print(f"  {who[:22]:22s} {n:5d} {c['won']:5d} {c['drawn']:5d} {c['lost']:5d}  {100 * c['drawn'] / n:5.1f}%  "
                  + ', '.join(f'{k} {v}' for k, v in reasons[who].most_common()))

    print(f'\n2. {team} v{"/".join(sorted(versions))}: material at the end (its men minus the opponent\'s)')
    print('  band               ' + ''.join(f'{kind:>14s}' for kind in ('won', 'drawn', 'lost')) + '   score in the band')
    for label, _, _ in BANDS:
        w, d, l = (bands[kind][label] for kind in ('won', 'drawn', 'lost'))
        n = w + d + l
        print(f"  {label:18s} " + ''.join(f'{bands[kind][label]:14d}' for kind in ('won', 'drawn', 'lost'))
              + (f'   {100 * (w + d / 2) / n:5.1f}% of {n}' if n else ''))
    n = len(drawn)
    if n:
        shuffles = sorted(r['shuffle'] for r in drawn)
        plies = sorted(r['plies'] for r in drawn)
        print(f"\n  its {n} drawn games: bare (no pawn, rook or queen on the board) {sum(r['bare'] for r in drawn)}; "
              f"three points or more ahead {len(ahead)}, of them five or more {sum(r['diff'] >= 5 for r in drawn)}; "
              f"three or more behind {sum(r['diff'] <= -3 for r in drawn)}")
        print(f"  plies: median {plies[n // 2]}; plies at the end without a capture or pawn move: median {shuffles[n // 2]}, "
              f"under 12 in {sum(s < 12 for s in shuffles)}, 40 or more in {sum(s >= 40 for s in shuffles)}")
        print(f"  moves in its last six that undo its previous move: mean {sum(r['ours'] for r in drawn) / n:.2f}; "
              f"the opponent's: {sum(r['theirs'] for r in drawn) / n:.2f}")
        for label, rows in (('ahead by 3 or more', ahead), ('level or within 2', [r for r in drawn if abs(r['diff']) <= 2]),
                            ('behind by 3 or more', [r for r in drawn if r['diff'] <= -3])):
            if rows:
                print(f"    {label:20s} {len(rows):4d}: its undoing moves {sum(r['ours'] for r in rows) / len(rows):.2f} of 5, "
                      f"the opponent's {sum(r['theirs'] for r in rows) / len(rows):.2f}; bare {sum(r['bare'] for r in rows)}")
    if ahead:
        print(f'\n3. Drawn while three points or more ahead ({len(ahead)}): lead, plies, shuffle, its men, the opponent\'s men, opponent')
        for r in sorted(ahead, key=lambda r: -r['diff'])[:40]:
            print(f"  +{r['diff']:<3d} {r['plies']:4d} {r['shuffle']:4d}  {r['mine']:12s} {r['yours']:12s} {r['other'][:18]:18s} {r['name'][:28]}")


if __name__ == '__main__':
    main()
