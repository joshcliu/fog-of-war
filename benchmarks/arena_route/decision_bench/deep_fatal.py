#!/usr/bin/env python3
"""In a game study with the deep check on: was the move that lost the king one the deep check put in?

  python deep_fatal.py RUN [ARM]

For every game of ARM (default DE) that the candidate lost with its king taken, the candidate's last move
(after which the king could be taken) is looked up in its own metrics (RUN/metrics/ARM-*.candidate.jsonl): did
the deep check replace the search's move on that turn, and would the search's own move (deepSearchedMove) have
left the king safe on the true board? Also, over all turns, how often a replacement and how often a move the
deep check left alone was a king move, and how often each left the king to be taken at once.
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


def king_hangs(text, white, move):
    """After `move` by the side `white` on the board `text`: can the other side take the king at once?"""
    b = board_of(text, white)
    try:
        b.push(chess.Move.from_uci(move))
    except Exception:
        return None
    k = b.king(white)
    return None if k is None else b.is_attacked_by(not white, k)


run = sys.argv[1]
arm = sys.argv[2] if len(sys.argv) > 2 else 'DE'
c = collections.Counter()
for path in sorted(glob.glob(f'{run}/games/{arm}-*.json.gz')):
    g = json.load(gzip.open(path, 'rt'))
    name = os.path.basename(path)[:-len('.json.gz')]
    white = g['white'] == arm
    fr = g['frames']
    turns = []
    try:
        for line in open(f'{run}/metrics/{name}.candidate.jsonl'):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if 'choice' in m:
                turns.append(m)
    except OSError:
        c['no metrics'] += 1
        continue
    mine = [k for k in range(len(fr) - 1) if (k % 2 == 0) == white]      # plies at which the candidate moved
    c['games'] += 1
    for i, k in enumerate(mine):
        move = fr[k + 1].get('move')
        if not move or i >= len(turns):
            continue
        m = turns[i]
        if m.get('choice') != move:
            c['turns not matched'] += 1
            continue
        replaced = bool(m.get('deepOverride'))
        tag = 'replaced' if replaced else 'ran, kept' if 'deepSeconds' in m else 'not run'
        c[f'{tag}: turns'] += 1
        man = fr[k]['board'][chess.parse_square(move[:2])].lower()
        c[f'{tag}: king moves'] += man == 'k'
        hung = king_hangs(fr[k]['board'], white, move)
        c[f'{tag}: king left'] += bool(hung)
        if replaced and m.get('deepSearchedMove'):
            was = king_hangs(fr[k]['board'], white, m['deepSearchedMove'])
            c['replaced: the search move left the king'] += bool(was)
            if hung and was is False:
                c['replaced: king left where the search move was safe'] += 1
            if was and hung is False:
                c['replaced: king saved where the search move left it'] += 1
    lost = (g['result'] == '0-1') == white and g['result'] != '1/2-1/2'
    if lost:
        c['lost'] += 1
        if mine and len(turns) >= len(mine):
            k = mine[-1]; m = turns[len(mine) - 1]
            if m.get('choice') == fr[k + 1].get('move'):
                if king_hangs(fr[k]['board'], white, m['choice']):
                    c['lost: last move left the king'] += 1
                    if m.get('deepOverride'):
                        c['lost: that move was a replacement'] += 1
                        if m.get('deepSearchedMove') and king_hangs(fr[k]['board'], white, m['deepSearchedMove']) is False:
                            c['lost: replacement, the search move was safe'] += 1
print(f'{run} arm {arm}')
for key in sorted(c):
    print(f'  {key:55s} {c[key]}')
for tag in ('replaced', 'ran, kept', 'not run'):
    n = c[f'{tag}: turns']
    if n:
        print(f"  {tag:10s} {n:6d} turns: king moves {100 * c[f'{tag}: king moves'] / n:5.1f}%, king left to be taken {100 * c[f'{tag}: king left'] / n:5.2f}%")
