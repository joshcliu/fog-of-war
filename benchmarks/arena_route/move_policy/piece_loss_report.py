#!/usr/bin/env python3
"""For the exchanges the candidate lost: how much chance did its belief give, before its move, to an enemy
man attacking the piece that was then captured?

  python piece_loss_report.py RUN ARM check.txt

Joins belief_check "R" lines (see game_events.py) with the games: an exchange is the capture of one of our
pieces and any immediate recaptures on the same square; it is lost if we come out behind. Split by whether
we could see the capturing man when we moved. Run next to referee.py.
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
BANDS = ((0, .02), (.02, .1), (.1, .3), (.3, .7), (.7, 1.01))


def main():
    run, arm, check = sys.argv[1:4]
    risk = {}
    for line in open(check):
        t = line.split()
        if len(t) == 11 and t[0] == 'R':
            risk[(t[1], int(t[3]), int(t[4]))] = (float(t[7]), t[6] == '1', float(t[8]))
    games = {k[0] for k in risk}
    groups = collections.defaultdict(list)
    for name in sorted(games):
        game = json.load(gzip.open(f'{run}/games/{name}.json.gz', 'rt'))
        frames = game['frames']
        moves = [f['move'] for f in frames[1:]]
        side = 'white' if name.endswith('white') else 'black'
        ours = side == 'white'
        board = FowBoard()
        captures = []
        for uci in moves:
            move = board.parse_uci(uci)
            victim = board.piece_at(move.to_square)
            captures.append((move.to_square, VALUE[victim.piece_type], move.from_square, victim.piece_type) if victim else None)
            board.push(move)
        ply = 0
        while ply < len(moves):
            if not captures[ply]:
                ply += 1
                continue
            # One exchange: a capture and the immediate recaptures on the same square. It belongs to the side that lost the first man.
            square, lost, origin, kind = captures[ply]
            net, sign, end = -lost, 1, ply + 1
            while end < len(moves) and captures[end] and captures[end][0] == square:
                net += sign * captures[end][1]
                sign, end = -sign, end + 1
            started_by_opponent = (ply % 2 == 0) != ours
            if started_by_opponent and ply > 0 and kind not in (chess.PAWN, chess.KING) and net < 0:
                decision = ply - 1                                           # our move before the capture
                view, truth = frames[decision][side], frames[decision]['board']
                seen = view[origin] == truth[origin]
                number = decision // 2 + 1 if ours else decision // 2 + 2
                found = risk.get((name, number, square))
                if found:
                    groups['seen' if seen else 'unseen'].append((found[0], found[1], -net, found[2]))
                else:
                    groups['unmatched'].append(None)
            ply = end
    print(f"{len(games)} games; lost exchanges without a belief line: {len(groups['unmatched'])}")
    for label in ('unseen', 'seen'):
        rows = groups[label]
        total = sum(r[2] for r in rows)
        print(f'  lost exchanges started by a man we could {"not " if label == "unseen" else ""}see: {len(rows)}, {total / len(games):.2f} pawns a game')
        for low, high in BANDS:
            band = [r for r in rows if low <= r[0] < high]
            if band:
                print(f"    belief gave an attack on the piece {100 * low:.0f}-{100 * min(high, 1):.0f}%: {len(band)} exchanges ({100 * len(band) / len(rows):.0f}%), "
                      f"{sum(r[2] for r in band) / len(games):.2f} pawns a game ({100 * sum(r[2] for r in band) / total:.0f}%); guarded {sum(r[1] for r in band)}; "
                      f"mean share by boards {100 * sum(r[3] for r in band) / len(band):.0f}%")


if __name__ == '__main__':
    main()
