#!/usr/bin/env python3
"""What the large unforced errors are, team by team (arena_accuracy.py's move file and the replays).

  python big_errors.py ACCURACY.jsonl SIZE MIN_LIVE "TEAM,TEAM,..."|* DIR [DIR ...]

An unforced error: a live own move (score before above -0.7) that gives away SIZE or more after an opponent
move that gave away less than 0.15. Each is put into one kind by what follows on the board:
  king lost            the move leaves the king to be taken (the game ends)
  moved man taken      the opponent's reply takes the man just moved (by value: queen, rook, minor, pawn),
                       split by whether the move was a capture, and whether the taker's square was in view
  other man taken      the reply takes another of our men: unseen taker / seen taker
  king attacked        the reply attacks our king (no capture): from a square we do not see / one we see
  quiet                none of these: the reply neither takes nor attacks the king (a missed tactic, a slow loss)
Per team and version: every kind per 100 live own moves.
"""
import collections
import glob
import gzip
import json
import os
import sys

import chess


def board_of(text, white_to_move):
    b = chess.Board(None)
    for q, c in enumerate(text):
        if c not in '-?':
            b.set_piece_at(q, chess.Piece.from_symbol(c))
    b.turn = white_to_move
    return b


def main():
    acc, size, least, teams, dirs = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5:]
    only = None if teams == '*' else set(teams.split(','))
    games = collections.defaultdict(dict)
    for line in open(acc):
        m = json.loads(line)
        games[m['game']][m['ply']] = m
    paths = {}
    for d in dirs:
        for f in glob.glob(d + '/*.json*'):
            paths.setdefault(os.path.basename(f), f)
    S = collections.defaultdict(collections.Counter)
    for gid, mv in games.items():
        if gid not in paths:
            continue
        g = None
        for ply, m in sorted(mv.items()):
            key = (m['team'], m['version'])
            if only and m['team'] not in only:
                continue
            if m['before'] <= -.7:
                continue
            S[key]['live'] += 1
            prev = mv.get(ply - 1)
            if m['error'] < size or (prev and prev['error'] >= .15):
                continue
            if g is None:
                f = paths[gid]
                g = json.load(gzip.open(f, 'rt') if f.endswith('.gz') else open(f))
            fr = g['frames']; L = len(fr) - 1
            white = ply % 2 == 0
            colour = 'white' if white else 'black'
            view0 = fr[ply].get(colour) or ''
            S[key]['all'] += 1
            S[key]['from level or better'] += m['before'] >= -.3
            if m.get('fatal'):
                S[key]['king lost' + (' (king move)' if m['man'] == 'k' else ' (other move)')] += 1
                continue
            if ply + 2 > L or not fr[ply + 2].get('move'):
                S[key]['quiet'] += 1
                continue
            mine = fr[ply + 1]['move']; reply = fr[ply + 2]['move']
            to = chess.parse_square(mine[2:4]); rf, rt = chess.parse_square(reply[:2]), chess.parse_square(reply[2:4])
            after = fr[ply + 1]['board']
            unseen = len(view0) == 64 and view0[rf] == '?'
            if after[rt] != '-':
                if rt == to:
                    name = {'q': 'queen', 'r': 'rook', 'n': 'minor', 'b': 'minor', 'p': 'pawn', 'k': 'king'}.get(m['man'], 'man')
                    S[key][f"moved {name} taken{' after a capture' if m['capture'] else ''}"] += 1
                    S[key]['moved man taken, taker unseen'] += unseen
                    S[key]['moved man taken'] += 1
                else:
                    S[key]['other man taken, ' + ('unseen taker' if unseen else 'seen taker')] += 1
                continue
            b2 = board_of(fr[ply + 2]['board'], white)
            king = b2.king(white)
            view2 = fr[ply + 2].get(colour) or ''
            checkers = list(b2.attackers(not white, king)) if king is not None else []
            if checkers:
                S[key]['king attacked, ' + ('from the fog' if all(len(view2) == 64 and view2[a] == '?' for a in checkers) else 'in view')] += 1
            else:
                S[key]['quiet'] += 1
    kinds = sorted({k for s in S.values() for k in s if k not in ('live', 'all', 'from level or better', 'moved man taken', 'moved man taken, taker unseen')})
    for key, s in sorted(S.items(), key=lambda kv: kv[1]['all'] / max(1, kv[1]['live'])):
        if s['live'] < least:
            continue
        live = s['live']
        print(f"{key[0]} v{key[1]}: {live} live moves; unforced errors of {size} or more: {s['all']} = {100 * s['all'] / live:.2f} per 100 "
              f"({100 * s['from level or better'] / max(1, s['all']):.0f}% from level or better); moved man taken {100 * s['moved man taken'] / live:.2f} "
              f"(taker unseen {s['moved man taken, taker unseen']} of {s['moved man taken']})")
        print('     ' + '; '.join(f"{k} {100 * s[k] / live:.2f}" for k in kinds if s[k]))


if __name__ == '__main__':
    main()
