#!/usr/bin/env python3
"""How many unseen attacks on the enemy king were on offer in our games, and how many we made.

  python attack_opportunities.py RUN[:ARM,...] [RUN...]

At every turn of the candidate, on the true board: the legal moves after which a man of ours could take the enemy
king next move and the opponent cannot see that man (its square is hidden in the opponent's view after the move),
where no such attack stood before the move. A turn with such a move is an opportunity. Per arm: opportunities a
game, how often the move played was one, and for those played how often the opponent's reply left its king
capturable. Also split by whether the attacking man could be taken by anything on the true board (a free attack
costs nothing if it fails). Run next to referee.py. Referee truth; for audit after the games only.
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
    """Squares of our men that could take the enemy king now and that the opponent cannot see."""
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


def main():
    arms = collections.defaultdict(lambda: collections.Counter())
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
            us = color == 'white'
            board = FowBoard()
            c = arms[arm]
            c['games'] += 1
            for ply, uci in enumerate(moves):
                move = board.parse_uci(uci)
                if (ply % 2 == 0) == us and board.king(not us) is not None and board.king(us) is not None:
                    c['turns'] += 1
                    if not unseen_attackers(board, us):
                        offers, free_offers, played, played_free = 0, 0, False, False
                        for option in fow_moves(board):
                            if board.piece_at(option.to_square) and board.piece_at(option.to_square).piece_type == chess.KING:
                                continue
                            after = board.copy(stack=False)
                            after.push(option)
                            hidden = unseen_attackers(after, us)
                            if not hidden:
                                continue
                            takers = {m.to_square for m in fow_moves(after)}
                            free = not any(s in takers for s in hidden)
                            offers += 1
                            free_offers += free
                            if option == move:
                                played, played_free = True, free
                        if offers:
                            c['opportunity turns'] += 1
                            c['free opportunity turns'] += free_offers > 0
                            c['played'] += played
                            c['played free'] += played_free
                            if played and ply + 1 < len(moves):
                                after = board.copy(stack=False)
                                after.push(move)
                                after.push(after.parse_uci(moves[ply + 1]))
                                king = after.king(not us)
                                open_ = king is None or any(m.to_square == king for m in fow_moves(after))
                                c['played, king left'] += open_
                                c['played free, king left'] += open_ and played_free
                board.push(move)
    print('arm     games  turns | opportunity turns a game (free) | played a game (free) | share of opportunities played | king left after played (free)')
    for arm in sorted(arms):
        c = arms[arm]
        g = c['games']
        print(f"{arm:7s} {g:5d} {c['turns']:6d} | {c['opportunity turns'] / g:5.2f} ({c['free opportunity turns'] / g:5.2f}) | {c['played'] / g:5.2f} ({c['played free'] / g:5.2f}) | "
              f"{100 * c['played'] / max(1, c['opportunity turns']):5.1f}% | {c['played, king left']}/{c['played']} = {100 * c['played, king left'] / max(1, c['played']):.0f}% "
              f"({c['played free, king left']}/{c['played free']})")


if __name__ == '__main__':
    main()
