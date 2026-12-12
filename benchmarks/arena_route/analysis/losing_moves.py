#!/usr/bin/env python3
"""The move on which a lost game turned, from arena_accuracy.py's move file and the replays.

  python losing_moves.py ACCURACY.jsonl TEAM VERSIONS "OPPONENT,..."|* DIR [DIR ...] [--list N]

For every game TEAM lost: its last own move from a score above -0.3 that gave away 0.3 or more and after which
its score before an own move never came back above -0.3 ("the turn"). Games with no such move slid without one.
For the turn: own move number and how many own moves before the end, the man moved, capture or not, the score
before and the error, and what the opponent did next: took a man (which, and whether the taker stood on a square
we did not see when we chose the move), attacked our king from a square we did not see, or neither.
Then counts by kind, and with --list N the first N turns one a line.
"""
import collections
import glob
import gzip
import json
import os
import statistics
import sys

import chess

VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def board_of(text, white_to_move):
    b = chess.Board(None)
    for q, c in enumerate(text):
        if c not in '-?':
            b.set_piece_at(q, chess.Piece.from_symbol(c))
    b.turn = white_to_move
    return b


def main():
    args = sys.argv[1:]
    show = 0
    if '--list' in args:
        k = args.index('--list'); show = int(args[k + 1]); del args[k:k + 2]
    acc, team, vers, opp, dirs = args[0], args[1], args[2], args[3], args[4:]
    moves = collections.defaultdict(dict)
    for line in open(acc):
        m = json.loads(line)
        if m['team'] == team:
            moves[m['game']][m['ply']] = m
    kinds = collections.Counter(); when = []; before_end = []; men = collections.Counter(); lines = []
    lost = turned = 0
    seen = set()
    for d in dirs:
        for f in sorted(glob.glob(d + '/*.json*')):
            base = os.path.basename(f)
            if base in seen or base not in moves:
                continue
            g = json.load(gzip.open(f, 'rt') if f.endswith('.gz') else open(f))
            seen.add(base)
            for colour in ('white', 'black'):
                other = 'black' if colour == 'white' else 'white'
                if g[colour] != team or (opp != '*' and g[other] not in opp.split(',')):
                    continue
                if vers != '*' and str(g.get(colour + 'Version')) not in vers.split(','):
                    continue
                white = colour == 'white'
                if g['result'] == '1/2-1/2' or (g['result'] == '1-0') == white:
                    continue
                lost += 1
                fr = g['frames']; L = len(fr) - 1
                own = sorted(k for k in moves[base] if (k % 2 == 0) == white)
                turn = None
                for k in reversed(own):
                    m = moves[base][k]
                    if m['before'] > -.3:
                        if m['error'] >= .3:
                            turn = k
                        break
                if turn is None:
                    kinds['no single move (slid, or the last good position was not followed by an error of 0.3)'] += 1
                    continue
                turned += 1
                m = moves[base][turn]
                n_own = turn // 2 + 1
                when.append(n_own); before_end.append((L - 1 - turn) // 2)
                men[m['man'] + (' capture' if m['capture'] else '')] += 1
                view0 = fr[turn].get(colour) or ''
                view1 = fr[turn + 1].get(colour) or ''
                kind = 'the game ended with it (king lost at once)' if m.get('fatal') else None
                detail = ''
                if kind is None and turn + 2 <= L and fr[turn + 2].get('move'):
                    reply = fr[turn + 2]['move']
                    rf, rt = chess.parse_square(reply[:2]), chess.parse_square(reply[2:4])
                    after = fr[turn + 1]['board']
                    taken = after[rt]
                    b2 = board_of(fr[turn + 2]['board'], white)
                    king = b2.king(white)
                    checkers = b2.attackers(not white, king) if king is not None else []
                    view2 = fr[turn + 2].get(colour) or ''
                    if taken != '-':
                        # the taker's square before our move: did we see it when we chose? (it had not moved yet)
                        unseen = len(view0) == 64 and view0[rf] == '?'
                        mv = fr[turn + 1]['move']
                        moved_to = chess.parse_square(mv[2:4])
                        what = 'the man we had just moved' if rt == moved_to else 'another man'
                        kind = f"they took {what} with a man we {'did not see' if unseen else 'saw'} when we moved"
                        detail = f'{taken.lower()} taken on {reply[2:4]} by {after[rf].lower()}'
                    elif checkers and all(len(view2) == 64 and view2[a] == '?' for a in checkers):
                        kind = 'they attacked our king from a square we do not see'
                    elif checkers:
                        kind = 'they attacked our king with a man we see'
                    else:
                        kind = 'no capture and no attack on the king at once'
                        detail = 'reply ' + reply
                kinds[kind or 'unknown'] += 1
                if len(lines) < show:
                    lines.append(f"   {base[:10]} vs {g[other][:16]:16s} own move {n_own:3d} ({(L - 1 - turn) // 2:2d} before the end) "
                                 f"{fr[turn + 1]['move']} {m['man']}{'x' if m['capture'] else ' '} score {m['before']:+.2f} error {m['error']:.2f} | {kind} {detail}")
    print(f'{team} v{vers} against {opp}: {lost} lost games, {turned} with a turn')
    if when:
        print(f'   the turn: own move median {statistics.median(when):.0f} (quartiles {statistics.quantiles(when, n=4)[0]:.0f} and {statistics.quantiles(when, n=4)[2]:.0f}); '
              f'own moves before the end median {statistics.median(before_end):.0f}')
        print('   man moved:', dict(men.most_common()))
    for k, v in kinds.most_common():
        print(f'   {v:4d}  {k}')
    for line in lines:
        print(line)


if __name__ == '__main__':
    main()
