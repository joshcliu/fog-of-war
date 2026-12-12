#!/usr/bin/env python3
"""Of the turns that offered an unseen attack on the enemy king: did we see the king, and what did the bot think?

  python attack_known.py RUN[:ARM,...] [RUN...]

An opportunity is as in attack_opportunities.py. For each: whether the enemy king's square was visible in the
candidate's own view before the move (then every board of its belief has the king there and the attack is
certain to exist), the size of its belief at that turn (from the game's metrics file), whether an attack was
played, and after a played attack whether the opponent left its king. By ply band as well. Referee truth; for
audit after the games only. Run next to referee.py.
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves, observation  # noqa: E402


def unseen_attackers(board, us):
    king = board.king(not us)
    if king is None:
        return []
    saved = board.turn
    board.turn = us
    squares = {m.from_square for m in fow_moves(board) if m.to_square == king}
    board.turn = saved
    if not squares:
        return []
    view = observation(board, not us)
    return [s for s in squares if view[s] == '?']


def lines(path):
    out = []
    try:
        for line in open(path):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except FileNotFoundError:
        pass
    return out


def main():
    table = collections.defaultdict(collections.Counter)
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
            frames = game['frames']
            moves = [f['move'] for f in frames[1:]]
            us = color == 'white'
            metrics = lines(f'{run}/metrics/{name}.candidate.jsonl')
            board = FowBoard()
            for ply, uci in enumerate(moves):
                move = board.parse_uci(uci)
                if (ply % 2 == 0) == us and board.king(not us) is not None and board.king(us) is not None and not unseen_attackers(board, us):
                    offers = []
                    for option in fow_moves(board):
                        victim = board.piece_at(option.to_square)
                        if victim and victim.piece_type == chess.KING:
                            continue
                        after = board.copy(stack=False)
                        after.push(option)
                        if unseen_attackers(after, us):
                            offers.append(option)
                    if offers:
                        king = board.king(not us)
                        seen = frames[ply][color][king] == frames[ply]['board'][king]
                        m = metrics[ply // 2] if ply // 2 < len(metrics) else {}
                        boards = m.get('positions') or 0
                        size = 'belief <=128' if boards <= 128 else 'belief <=2000' if boards <= 2000 else 'belief >2000'
                        band = 'ply <30' if ply < 30 else 'ply 30-59' if ply < 60 else 'ply 60-99' if ply < 100 else 'ply 100+'
                        played = move in offers
                        left = False
                        if played and ply + 1 < len(moves):
                            after = board.copy(stack=False)
                            after.push(move)
                            after.push(after.parse_uci(moves[ply + 1]))
                            k = after.king(not us)
                            left = k is None or any(x.to_square == k for x in fow_moves(after))
                        for key in ('all', 'king seen' if seen else 'king not seen', size, band,
                                    ('king seen, ' if seen else 'king not seen, ') + size):
                            c = table[(arm, key)]
                            c['n'] += 1
                            c['played'] += played
                            c['left'] += left
                board.push(move)
    print('arm      group                              turns  played (share)   king left after played')
    for (arm, key) in sorted(table):
        c = table[(arm, key)]
        print(f"{arm:8s} {key:32s} {c['n']:6d}  {c['played']:5d} ({100 * c['played'] / c['n']:4.1f}%)   {c['left']:3d} of {c['played']:3d}"
              + (f" = {100 * c['left'] / c['played']:.0f}%" if c['played'] else ''))


if __name__ == '__main__':
    main()
