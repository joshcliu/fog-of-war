#!/usr/bin/env python3
"""Replay cases from our own study games: turns on which an unseen attack on the enemy king was on offer.

  python attack_cases.py LIMIT MIN_PLY MAX_PLY RUN[:ARM,ARM...] [RUN...] > cases.jsonl      (summary on stderr)

A turn of the candidate is an opportunity when, on the true board, no man of ours could take the enemy king
unseen before the move and at least one legal move makes that so (the definition of attack_opportunities.py).
One opportunity is taken per game side (picked by a hash of the game's name among those between MIN_PLY and
MAX_PLY), and LIMIT game sides are taken evenly across the list. Each case replays the candidate's private
history up to that turn and asks the bot for the move (as blunder_cases.py). `safe` lists the moves that make
the unseen attack, so the replay's share of "safe" replies is the share of attacks played. Extra fields:
`offers` (how many such moves), `played` (the game's own move was one), `arm`. Run next to referee.py. Referee
truth is used to label the cases only; the bot sees its own history.
"""
import glob
import gzip
import hashlib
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


def main():
    limit, min_ply, max_ply = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    found = []
    sides = 0
    for spec in sys.argv[4:]:
        run, _, arms = spec.partition(':')
        wanted = set(arms.split(',')) if arms else None
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            name = path.rsplit('/', 1)[1][:-len('.json.gz')]
            arm, _, color = name.rsplit('-', 2)
            if wanted and arm not in wanted:
                continue
            try:
                game = json.load(gzip.open(path, 'rt'))
            except Exception:
                continue
            sides += 1
            frames = game['frames']
            moves = [f['move'] for f in frames[1:]]
            us = color == 'white'
            index = 0 if us else 1
            board = FowBoard()
            fens, options = [board.fen(en_passant='fen')], []
            for ply, uci in enumerate(moves):
                move = board.parse_uci(uci)
                if (ply % 2 == 0) == us and min_ply <= ply <= max_ply and board.king(not us) is not None and board.king(us) is not None \
                        and not unseen_attackers(board, us):
                    offers, legal = [], 0
                    for option in fow_moves(board):
                        legal += 1
                        victim = board.piece_at(option.to_square)
                        if victim and victim.piece_type == chess.KING:
                            continue
                        after = board.copy(stack=False)
                        after.push(option)
                        if unseen_attackers(after, us):
                            offers.append(option.uci())
                    if offers:
                        options.append((ply, offers, legal))
                board.push(move)
                fens.append(board.fen(en_passant='fen'))
            if not options:
                continue
            pick = int(hashlib.sha256(name.encode()).hexdigest()[:8], 16) % len(options)
            ply, offers, legal = options[pick]
            turns, truths = [], []
            for k in range(index, ply + 1, 2):
                views = [frames[k][color]] if k == 0 else [frames[k - 1][color], frames[k][color]]
                turns.append(dict(views=views, bank=round(frames[k]['clocks'][index], 3), move=moves[k]))
                truths.append(fens[k])
            found.append(dict(id=f'{name}-{ply}-0', set='attack', arenaId=name, ply=ply, color=color, turns=turns, truths=truths,
                              safe=offers, legal=legal, recordedMove=moves[ply], fen=fens[ply],
                              offers=len(offers), played=moves[ply] in offers, arm=arm))
    step = max(1., len(found) / max(1, limit))
    taken = [found[int(i * step)] for i in range(min(limit, len(found)))]
    for case in taken:
        print(json.dumps(case))
    print(f'{sides} game sides read, {len(found)} with an opportunity in range, {len(taken)} cases; '
          f'the game played an attack in {sum(c["played"] for c in taken)}; mean ply {sum(c["ply"] for c in taken) / max(1, len(taken)):.1f}; '
          f'mean offers {sum(c["offers"] for c in taken) / max(1, len(taken)):.1f} of {sum(c["legal"] for c in taken) / max(1, len(taken)):.1f} legal moves',
          file=sys.stderr)


if __name__ == '__main__':
    main()
