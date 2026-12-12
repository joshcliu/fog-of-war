#!/usr/bin/env python3
"""Every reply order against a scripted opening line, to a fixed depth: where does a scripted move lose the king?

  python lines_exhaust.py PLAYER.py LINE DEPTH [WORKERS [SHOW]]

LINE is a White line or, with a leading "b:", a Black line of the class OpeningLines in PLAYER.py (taken without
running the rest of the file, as lines_dry.py does; set FOW_LINE_GUARD as the package does). The opponent plays
every pseudo-legal move at each of its first DEPTH turns; we play what the line proposes from the view the referee
would send, until it proposes nothing (the search takes over: not followed further). Positions reached twice with
the same line state are followed once. Flagged, with one move order each (SHOW of them a kind, default 12):

  KING   a scripted move after which the opponent can take our king. "unseen" if the square the taker stands on
         was not visible to us when the move was proposed: the view could not have told us.
  QUEEN  a scripted move after which our queen can be taken by a lesser man, or by a queen we cannot take back.
  ILLEGAL a proposed move that cannot be played.

The wrapper alone is tested: in play each scripted move is also put to the worker, whose king check reads the
chance of these orders from the belief and refuses the move when it is 0.03 or more. A flagged order is one the
view cannot rule out; whether the veto catches it has to be played (see the test opponents v12-gap to v12-gap4).
"""
import collections
import copy
import multiprocessing
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lines_dry import load, takers, view  # noqa: E402


def state(lines):
    return tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in vars(lines).items()))


def clone(lines):
    new = copy.copy(lines)
    new.own = list(lines.own)
    return new


class Walk:
    def __init__(self, us):
        self.us = us
        self.seen = {}
        self.flags = collections.defaultdict(list)
        self.count = collections.Counter()

    def our_turn(self, board, lines, last, depth, path):
        """Our move: the line's proposal from the views the referee would send, then every reply."""
        key = (board._transposition_key(), state(lines), last)
        if self.seen.get(key, -1) >= depth:
            self.count['repeated'] += 1
            return
        self.seen[key] = depth
        now = view(board, self.us)
        lines = clone(lines)
        try:
            move = lines.propose([now] if last is None else [last, now])
        except Exception as error:  # a view the line's code does not expect
            self.flags['ERROR'].append((' '.join(path), repr(error)))
            return
        if move is None:
            self.count[f'line ended before our move {len(lines.own) + 1}'] += 1
            return
        if chess.Move.from_uci(move) not in board.pseudo_legal_moves:
            self.flags['ILLEGAL'].append((' '.join(path), move))
            return
        lines.played(move)
        board = board.copy(stack=False)
        board.push(chess.Move.from_uci(move))
        path = path + [move]
        self.count['scripted moves'] += 1
        hits = [m for m in board.pseudo_legal_moves
                if (p := board.piece_at(m.to_square)) and p.color == self.us and p.piece_type == chess.KING]
        if hits:
            unseen = all(now[m.from_square] == '?' for m in hits)
            self.flags['KING unseen' if unseen else 'KING seen'].append((' '.join(path), ' '.join(m.uci() for m in hits)))
            return
        for m in board.pseudo_legal_moves:
            p = board.piece_at(m.to_square)
            if p and p.color == self.us and p.piece_type == chess.QUEEN:
                taker = board.piece_at(m.from_square).piece_type
                after = board.copy(stack=False)
                after.push(m)
                back = any(x.to_square == m.to_square for x in after.pseudo_legal_moves)
                if taker != chess.QUEEN or not back:
                    kind = 'QUEEN unseen' if now[m.from_square] == '?' else 'QUEEN seen'
                    self.flags[kind].append((' '.join(path), m.uci()))
                    break
        if depth == 0:
            self.count['depth reached'] += 1
            return
        self.their_turn(board, lines, view(board, self.us), depth, path)

    def their_turn(self, board, lines, last, depth, path):
        for m in list(board.pseudo_legal_moves):
            nxt = board.copy(stack=False)
            nxt.push(m)
            if takers(nxt, not self.us, chess.KING):
                # The reply left its own king to be taken: the game is ours, nothing scripted follows.
                self.count['replies that lose their king'] += 1
                continue
            self.our_turn(nxt, lines, last, depth - 1, path + [m.uci()])


def branch(job):
    player, line, depth, prefix = job
    cls = load(player)
    white = not line.startswith('b:')
    os.environ['FOW_LINE_WHITE' if white else 'FOW_LINE_BLACK'] = line.split(':')[-1]
    us = chess.WHITE if white else chess.BLACK
    walk = Walk(us)
    lines = cls('white' if white else 'black', 1)
    board = chess.Board()
    if white:
        # Our first move, then the first reply given by the job.
        now = view(board, us)
        move = lines.propose([now])
        lines.played(move)
        board.push(chess.Move.from_uci(move))
        last = view(board, us)
        board.push(chess.Move.from_uci(prefix))
        walk.our_turn(board, lines, last, depth - 1, [move, prefix])
    else:
        board.push(chess.Move.from_uci(prefix))
        walk.our_turn(board, lines, None, depth - 1, [prefix])
    return dict(walk.flags), walk.count


def main():
    player, line, depth = sys.argv[1], sys.argv[2], int(sys.argv[3])
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    show = int(sys.argv[5]) if len(sys.argv) > 5 else 12
    board = chess.Board()
    if not line.startswith('b:'):
        cls = load(player)
        os.environ['FOW_LINE_WHITE'] = line
        first = cls('white', 1).propose([view(board, chess.WHITE)])
        if first is None:
            sys.exit('the line proposes no first move')
        board.push(chess.Move.from_uci(first))
    jobs = [(player, line, depth, m.uci()) for m in board.pseudo_legal_moves]
    with multiprocessing.Pool(workers) as pool:
        results = pool.map(branch, jobs, chunksize=1)
    flags, count = collections.defaultdict(list), collections.Counter()
    for f, c in results:
        for k, v in f.items():
            flags[k] += v
        count.update(c)
    print(f'{line}: every reply order to {depth} opponent moves; guard {os.environ.get("FOW_LINE_GUARD", "0")}')
    for k, v in sorted(count.items()):
        print(f'  {v:10d}  {k}')
    for kind in ('KING unseen', 'KING seen', 'QUEEN unseen', 'QUEEN seen', 'ILLEGAL', 'ERROR'):
        found = flags.get(kind, [])
        print(f'{kind}: {len(found)}')
        by_move = collections.defaultdict(list)
        for path, what in found:
            by_move[path.split()[-1] + ' as move ' + str(len(path.split()) // 2 + (0 if line.startswith('b:') else 1))].append((path, what))
        for label, items in sorted(by_move.items(), key=lambda kv: -len(kv[1])):
            print(f'  after {label}: {len(items)}')
            for path, what in sorted(items, key=lambda x: len(x[0]))[:show]:
                print(f'      {path}   -> {what}')


if __name__ == '__main__':
    main()
