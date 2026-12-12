#!/usr/bin/env python3
"""How open each team leaves its king to the fog, from saved replays, and what that costs.

  python arena_blind_exposure.py REPLAY_DIR [REPLAY_DIR ...] [--teams A,B] [--min-games N]

After each of a side's moves (the position it hands over), from that side's OWN view in the replay:

  a line from the king (8 directions) is OPEN if, walking outward, a square the side does not see comes before one
  of its own men or a man it sees. An enemy rook, bishop or queen could stand there, or arrive there, unseen.
  A knight square (8 around the king) is open if the side does not see it.
  A square attacked by one of the side's pawns counts as seen (a man standing there would show).

Counted per team and version: open lines after its moves (straight, diagonal, knight squares; only where the
opponent still has a man of that kind), share of moves with none, and per 100 moves: positions handed over in
which an unseen man does attack the king (blind attack standing) and kings lost at the reply.
Pooled over all sides: the chance of a standing blind attack and of losing the king at the reply by the number of
open lines, and the same for king moves alone. Reads saved files only (no request).
"""
import collections
import gzip
import json
import os
import sys

import chess

DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
JUMPS = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]
STAGES = [(10, 40), (40, 80), (80, 10**6)]


def games_in(dirs):
    seen = set()
    for d in dirs:
        for f in sorted(os.listdir(d)):
            # Arena files are named by game id, so one game saved in two folders is read once. A study's files are
            # named ARM-INDEX-COLOUR and repeat from study to study: those are told apart by their folder.
            study = f.endswith(('-white.json.gz', '-black.json.gz', '-white.json', '-black.json'))
            key = os.path.join(d, f) if study else f
            if f.startswith('.') or key in seen or f in ('fingerprints.json', 'holes.json', 'meta.json') or f.endswith('.row.json'):
                continue
            try:
                if f.endswith('.json.gz'):
                    g = json.load(gzip.open(os.path.join(d, f), 'rt'))
                elif f.endswith('.json'):
                    g = json.load(open(os.path.join(d, f)))
                else:
                    continue
            except (OSError, ValueError):
                continue
            seen.add(key)
            if isinstance(g, dict) and 'frames' in g and g.get('result') in ('1-0', '0-1', '1/2-1/2'):
                yield g


def to_board(text, white_to_move):
    b = chess.Board(None)
    for s, c in enumerate(text):
        if c.isalpha():
            b.set_piece_at(s, chess.Piece.from_symbol(c))
    b.turn = chess.WHITE if white_to_move else chess.BLACK
    return b


def exposure(board, view, white):
    """Open straight lines, open diagonals, open knight squares around the side's king, from its own view."""
    mine = (lambda c: c.isupper()) if white else (lambda c: c.islower())
    k = board.find('K' if white else 'k')
    if k < 0:
        return None
    pawn = 'P' if white else 'p'
    guarded = set()
    for s, c in enumerate(board):
        if c == pawn:
            f, r = s % 8, s // 8
            r2 = r + (1 if white else -1)
            if 0 <= r2 < 8:
                for f2 in (f - 1, f + 1):
                    if 0 <= f2 < 8:
                        guarded.add(r2 * 8 + f2)
    unknown = lambda s: view[s] == '?' and s not in guarded
    f0, r0 = k % 8, k // 8
    straight = diagonal = 0
    for i, (df, dr) in enumerate(DIRS):
        f, r = f0 + df, r0 + dr
        while 0 <= f < 8 and 0 <= r < 8:
            s = r * 8 + f
            c = board[s]
            if c.isalpha() and mine(c):
                break
            if unknown(s):
                if i < 4:
                    straight += 1
                else:
                    diagonal += 1
                break
            if view[s].isalpha():
                break
            f, r = f + df, r + dr
    knight = 0
    for df, dr in JUMPS:
        f, r = f0 + df, r0 + dr
        if 0 <= f < 8 and 0 <= r < 8:
            s = r * 8 + f
            if not (board[s].isalpha() and mine(board[s])) and unknown(s):
                knight += 1
    return k, straight, diagonal, knight


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    teams = None
    min_games = 15
    versus = '--versus' in sys.argv   # key each side by its opponent's name instead of its version
    for i, a in enumerate(sys.argv):
        if a == '--teams':
            teams = set(sys.argv[i + 1].split(','))
        if a == '--min-games':
            min_games = int(sys.argv[i + 1])
    args = [a for a in args if not (teams and a == ','.join(sorted(teams))) and not a.isdigit()]
    dirs = [a for a in args if os.path.isdir(a)]
    per = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.Counter()))
    games = collections.Counter()
    score = collections.Counter()
    pooled = collections.defaultdict(collections.Counter)
    kingmove = collections.defaultdict(collections.Counter)
    for g in games_in(dirs):
        frames = g['frames']
        names = {'white': g['white'], 'black': g['black']}
        vers = {'white': str(g.get('whiteVersion')), 'black': str(g.get('blackVersion'))}
        for colour in ('white', 'black'):
            white = colour == 'white'
            key = (names[colour], ('vs ' + names['black' if white else 'white']) if versus else vers[colour])
            games[key] += 1
            score[key] += 1. if g['result'] == ('1-0' if white else '0-1') else 0.5 if g['result'] == '1/2-1/2' else 0.
            start = 0 if white else 1
            for k in range(start, len(frames) - 1, 2):
                before, after = frames[k], frames[k + 1]
                if k < 10 or colour not in after:
                    continue
                board, view = after['board'], after[colour]
                e = exposure(board, view, white)
                if e is None:
                    continue
                ksq, straight, diagonal, knight = e
                low = board.lower() if white else board.upper()
                theirs = (lambda ch: sum(1 for c in board if c == (ch.lower() if white else ch.upper())))
                q, r, b, n = theirs('Q'), theirs('R'), theirs('B'), theirs('N')
                lines = (straight if q + r else 0) + (diagonal if q + b else 0)
                jumps = knight if n else 0
                pyb = to_board(board, not white)
                blind = any(view[a] == '?' for a in pyb.attackers(not white if True else white, ksq)) if False else \
                    any(view[a] == '?' for a in pyb.attackers(chess.BLACK if white else chess.WHITE, ksq))
                lost = k + 2 < len(frames) and frames[k + 2]['board'].find('K' if white else 'k') < 0
                moved_king = before['board'].find('K' if white else 'k') != ksq
                stage = next(i for i, (lo, hi) in enumerate(STAGES) if lo <= k < hi)
                for st in (stage, 'all'):
                    c = per[key][st]
                    c['n'] += 1; c['lines'] += lines; c['jumps'] += jumps; c['zero'] += lines == 0
                    c['three'] += lines >= 3; c['blind'] += blind; c['lost'] += lost; c['kingmoves'] += moved_king
                    c['kingmove_blind'] += moved_king and blind
                level = min(lines, 5)
                pooled[level]['n'] += 1; pooled[level]['blind'] += blind; pooled[level]['lost'] += lost
                if moved_king:
                    kingmove[level]['n'] += 1; kingmove[level]['blind'] += blind; kingmove[level]['lost'] += lost
    print('per team and version (after its own moves, ply 10 on); open lines = straight + diagonal the opponent can still use')
    print(f"  {'team, version':34s} games score | {'moves':>6s} open lines  none   3+   knight sq | blind attack standing /100  king lost /100 | "
          f"king moves /100  of them into a blind attack | open lines by stage 10-39, 40-79, 80+ | games ended by a blind attack on the king")
    order = sorted((k for k in per if games[k] >= min_games and (not teams or k[0] in teams)), key=lambda k: -score[k] / games[k])
    for key in order:
        c = per[key]['all']
        n = c['n']
        stages = '  '.join(f"{per[key][i]['lines'] / per[key][i]['n']:.2f}" if per[key][i]['n'] else ' n/a' for i in range(3))
        print(f"  {(key[0][:26] + ' v' + key[1]):34s} {games[key]:4d} {100 * score[key] / games[key]:5.1f}% | {n:6d}   {c['lines'] / n:5.2f}   {100 * c['zero'] / n:4.0f}% {100 * c['three'] / n:4.0f}%    {c['jumps'] / n:4.2f}    |"
              f"        {100 * c['blind'] / n:5.2f}                {100 * c['lost'] / n:5.2f}      |     {100 * c['kingmoves'] / n:5.1f}        {100 * c['kingmove_blind'] / max(1, c['kingmoves']):5.1f}%          | {stages} | {c['blind']:4d} = {100 * c['blind'] / games[key]:4.1f} per 100 games")
    for label, table in (('all moves', pooled), ('king moves only', kingmove)):
        print(f'pooled over every side, {label}: by open lines after the move')
        for level in sorted(table):
            c = table[level]
            print(f"  {level}{'+' if level == 5 else ' '}  {c['n']:7d} moves   blind attack standing {100 * c['blind'] / c['n']:5.2f}%   king lost at the reply {100 * c['lost'] / c['n']:5.2f}%")


if __name__ == '__main__':
    main()
