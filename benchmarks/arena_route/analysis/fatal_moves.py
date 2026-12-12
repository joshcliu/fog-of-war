#!/usr/bin/env python3
"""What did the belief say about the move that lost the king? (arena losses replayed through belief_check)

  python fatal_moves.py GAMES.jsonl.gz EVENTS.txt CHECK.txt

GAMES holds one lost game a line with `ours` (white or black), as belief_events.py reads it; EVENTS is
belief_events.py --every 1 --risk on it and CHECK belief_check's output on those events. For our seat in each
game: the last move we made (the one after which the king could be taken), whether the king was already
attacked on the true board before it (a check we did not answer) or the move itself exposed it, the share of
the belief's weight and of its boards on which the king was attacked before the move (T line), and on which
the move leaves the king capturable (K line). Run next to referee.py.
"""
import collections
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402

BANDS = ((0, 1e-9, 'none'), (1e-9, .001, 'under 0.1%'), (.001, .01, '0.1-1%'), (.01, .03, '1-3%'), (.03, .1, '3-10%'), (.1, .3, '10-30%'), (.3, 1.01, 'over 30%'))


def band(x):
    for low, high, name in BANDS:
        if low <= x < high:
            return name
    return 'none'


def main():
    games = [json.loads(line) for line in gzip.open(sys.argv[1], 'rt')]
    truth = {}                                   # (game, side, ply) -> fen at our turn
    game = side = None
    for line in open(sys.argv[2]):
        if line.startswith('G '):
            _, game, side = line.split()
        elif line.startswith('T '):
            fen = line[2:].strip()
            fields = fen.split()
            ply = (int(fields[5]) - 1) * 2 + (0 if fields[1] == 'w' else 1)
            truth[(game, side, ply)] = fen
    turns, risks, lost = {}, {}, set()
    for line in open(sys.argv[3]):
        t = line.split()
        if t[0] == 'K':
            risks[(t[1], t[2], int(t[3]))] = (t[4], float(t[5]), float(t[6]), int(t[7]))
        elif t[0] in ('R', 'Q'):
            continue
        elif len(t) >= 15 and t[2] != '-1':
            turns[(t[0], t[1], int(t[2]))] = dict(boards=int(t[3]), found=t[4] == '1', lift=float(t[5]), rank=int(t[6]), hit_weight=float(t[13]), hit_boards=float(t[14]))
        elif len(t) >= 3 and t[2] == '-1':
            lost.add((t[0], t[1]))
    rows = []
    for number, g in enumerate(games):
        side = g['ours'][0]
        other = 'black' if g['ours'] == 'white' else 'white'
        mine = [k for k in risks if k[0] == str(number) and k[1] == side]
        last_ply = len(g['moves']) - 1
        row = dict(id=g['id'], opponent=g['players'][other]['name'], version=g['players'][other]['version'], plies=len(g['moves']), side=side)
        key = (str(number), side, last_ply)
        if key not in risks or key not in turns or key not in truth:
            row['note'] = 'belief emptied before the end' if (str(number), side) in lost else ('no row for the last move' if mine else 'no rows')
            rows.append(row)
            continue
        board = chess.Board(truth[key].replace('~', ''))
        king = board.king(board.turn)
        row.update(move=risks[key][0], k_weight=risks[key][1], k_boards=risks[key][2], boards=turns[key]['boards'], found=turns[key]['found'], lift=turns[key]['lift'],
                   rank=turns[key]['rank'], t_weight=turns[key]['hit_weight'], t_boards=turns[key]['hit_boards'],
                   in_check=bool(king is not None and board.is_attacked_by(not board.turn, king)),
                   king_move=board.piece_type_at(chess.Move.from_uci(risks[key][0]).from_square) == chess.KING)
        rows.append(row)
    print(f'{"game":9s} {"opponent":20s} {"plies":>5s} {"move":6s} {"kind":22s} {"boards":>7s} {"true board":>12s} {"attacked now: weight, boards":>28s} {"move loses king: weight, boards":>31s}')
    kinds, by_weight, by_boards = collections.Counter(), collections.Counter(), collections.Counter()
    for r in sorted(rows, key=lambda r: r['plies']):
        if 'note' in r:
            print(f'{r["id"]:9s} {r["opponent"][:20]:20s} {r["plies"]:5d} {r["note"]}')
            kinds[r['note']] += 1
            continue
        kind = 'check not answered' if r['in_check'] else ('king stepped into it' if r['king_move'] else 'another man moved')
        kinds[kind] += 1
        by_weight[band(r['k_weight'])] += 1
        by_boards[band(r['k_boards'])] += 1
        standing = f'{r["lift"]:.2f}x #{r["rank"]}' if r['found'] else 'not tracked'
        print(f'{r["id"]:9s} {r["opponent"][:20]:20s} {r["plies"]:5d} {r["move"]:6s} {kind:22s} {r["boards"]:7d} {standing:>12s} {100 * r["t_weight"]:13.2f}% {100 * r["t_boards"]:12.2f}% {100 * r["k_weight"]:16.2f}% {100 * r["k_boards"]:12.2f}%')
    print()
    print('how the king was lost:', dict(kinds))
    print('stated chance that the fatal move loses the king at once, by weight: ', {name: by_weight[name] for _, _, name in BANDS if by_weight[name]})
    print('the same by plain share of boards:                                  ', {name: by_boards[name] for _, _, name in BANDS if by_boards[name]})


if __name__ == '__main__':
    main()
