#!/usr/bin/env python3
"""Is the belief's chance that our king is under attack accurate?

  python king_hit_calibration.py EVENTS.txt CHECK.txt

Joins belief_check "T" lines (which end with the share of the belief's weight, and of its boards, on
which the player's king is attacked) with the true boards in the events file. By band of the weighted
share: turns, mean share, how often the king really was attacked; the same bands by share of boards.
Run next to referee.py.
"""
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402

BANDS = ((0, .001), (.001, .01), (.01, .03), (.03, .1), (.1, .3), (.3, .6), (.6, 1.01))


def main():
    events, check = sys.argv[1:3]
    truth = {}
    game = side = None
    for line in open(events):
        if line.startswith('G '):
            _, game, side = line.split()
        elif line.startswith('T '):
            board = chess.Board(line[2:].strip())
            ply = (board.fullmove_number - 1) * 2 + (0 if board.turn else 1)
            king = board.king(board.turn)
            truth[(game, side, ply)] = king is not None and board.is_attacked_by(not board.turn, king)
    rows = []
    for line in open(check):
        t = line.split()
        if t and t[0] != 'R' and len(t) >= 15 and t[2] != '-1':
            key = (t[0], t[1], int(t[2]))
            if key in truth:
                rows.append((float(t[13]), float(t[14]), truth[key], int(t[3])))
    print(f'{len(rows)} turns; king really under attack on {sum(r[2] for r in rows)} ({100 * sum(r[2] for r in rows) / len(rows):.2f}%); '
          f'mean weighted share {100 * sum(r[0] for r in rows) / len(rows):.2f}%, mean share of boards {100 * sum(r[1] for r in rows) / len(rows):.2f}%')
    for label, column in (('by belief weight', 0), ('by share of boards', 1)):
        print(f'  {label}:')
        for low, high in BANDS:
            band = [r for r in rows if low <= r[column] < high]
            if band:
                print(f"    {100 * low:5.1f}-{100 * min(high, 1):3.0f}%: {len(band):6d} turns, mean share {100 * sum(r[column] for r in band) / len(band):5.1f}%, "
                      f"king attacked {sum(r[2] for r in band):4d} ({100 * sum(r[2] for r in band) / len(band):5.1f}%)")


if __name__ == '__main__':
    main()
