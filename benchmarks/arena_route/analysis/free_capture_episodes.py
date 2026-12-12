#!/usr/bin/env python3
"""Free men on offer: how often a side takes a man that nothing guards, and what it does when it does not.

  python free_capture_episodes.py RUN[:ARM,...] [RUN...]

On the true board, at a side's turn, a man of the other side (not the king) is free when the side has a legal
capture of it and no enemy man could take back on that square. The side always sees such a man (a capture's
destination is visible); what it cannot see is whether a hidden man guards it. An episode is a run of
consecutive own turns on which the same man on the same square is free. Per side (v11; the candidate arms
together), by the man's worth and by whether the cheapest capturer is worth less than, as much as or more than
the man: episodes, taken on the first turn, taken on a later turn, never taken (the man moved away, was guarded
or the capturer was lost), and for the first turns on which it was not taken what was played instead. Referee
truth; for audit after the games only. Run next to referee.py.
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def free_men(board, mover):
    """{square: (victim worth, cheapest capturer worth)} for the men the mover can take with nothing taking back."""
    out = {}
    for option in fow_moves(board):
        victim = board.piece_at(option.to_square)
        if not victim or victim.color == mover or victim.piece_type == chess.KING:
            continue
        capturer = board.piece_at(option.from_square)
        after = board.copy(stack=False)
        after.push(option)
        if after.attackers(not mover, option.to_square):
            continue
        worth = 100 if capturer.piece_type == chess.KING else VALUE[capturer.piece_type]
        old = out.get(option.to_square)
        out[option.to_square] = (VALUE[victim.piece_type], min(worth, old[1]) if old else worth)
    return out


def main():
    table = collections.defaultdict(collections.Counter)
    instead = collections.defaultdict(collections.Counter)
    for spec in sys.argv[1:]:
        run, _, wanted = spec.partition(':')
        wanted = set(wanted.split(',')) if wanted else None
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            name = path.rsplit('/', 1)[1][:-len('.json.gz')]
            arm, _, color = name.rsplit('-', 2)
            if wanted and arm not in wanted:
                continue
            try:
                game = json.load(gzip.open(path, 'rt'))
            except Exception:
                continue
            moves = [f['move'] for f in game['frames'][1:]]
            candidate_white = color == 'white'
            board = FowBoard()
            open_episodes = {True: {}, False: {}}        # mover -> {square: (key, turns so far)}
            for ply, uci in enumerate(moves):
                move = board.parse_uci(uci)
                mover = ply % 2 == 0
                side = 'candidate' if mover == candidate_white else 'v11'
                if board.king(mover) is not None and board.king(not mover) is not None:
                    free = free_men(board, mover)
                    episodes = open_episodes[mover]
                    for square in list(episodes):
                        if square not in free:
                            table[episodes.pop(square)[0]]['never taken'] += 1
                    victim_here = board.piece_at(move.to_square)
                    for square, (worth, cheapest) in free.items():
                        if square not in episodes:
                            kind = 'capturer worth less' if cheapest < worth else 'capturer worth as much' if cheapest == worth else 'capturer worth more'
                            key = (side, 'pawn' if worth == 1 else 'minor piece' if worth == 3 else 'rook' if worth == 5 else 'queen', kind)
                            episodes[square] = (key, 0)
                            table[key]['episodes'] += 1
                        key, turns = episodes[square]
                        if move.to_square == square:
                            table[key]['taken at once' if turns == 0 else 'taken later'] += 1
                            del episodes[square]
                        else:
                            if turns == 0:
                                if victim_here and victim_here.piece_type == chess.KING:
                                    what = 'took the king'
                                elif victim_here:
                                    other = VALUE[victim_here.piece_type]
                                    what = 'took a man worth more' if other > worth else 'took a man worth as much' if other == worth else 'took a man worth less'
                                else:
                                    piece = board.piece_at(move.from_square)
                                    what = 'king move' if piece and piece.piece_type == chess.KING else 'other quiet move'
                                instead[key][what] += 1
                            episodes[square] = (key, turns + 1)
                board.push(move)
            for mover in (True, False):
                for key, turns in open_episodes[mover].values():
                    table[key]['open at the end'] += 1
    print('side       man          cheapest capturer        episodes  taken at once  taken later  never taken  open at end | not taken at once: what was played')
    for key in sorted(table):
        c = table[key]
        n = c['episodes']
        other = ', '.join(f'{k} {v}' for k, v in instead[key].most_common())
        print(f"{key[0]:10s} {key[1]:12s} {key[2]:24s} {n:6d}    {c['taken at once']:5d} ({100 * c['taken at once'] / n:4.1f}%)  {c['taken later']:5d} ({100 * c['taken later'] / n:4.1f}%)  "
              f"{c['never taken']:5d} ({100 * c['never taken'] / n:4.1f}%)  {c['open at the end']:4d}    | {other}")


if __name__ == '__main__':
    main()
