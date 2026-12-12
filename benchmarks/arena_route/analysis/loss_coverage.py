#!/usr/bin/env python3
"""Were the candidate's material and king losses on boards its search had in front of it?

For every exchange the candidate lost (and its final king-losing move), look up the search that
chose the candidate's previous move and report whether the true board was in the belief and among
the search boards. Needs arms run with FOW_TRUTH_SHARE set (0 reports without using it).

  python loss_coverage.py runs/know-v1 [ARM ...]

Run on the compute host next to referee.py.
"""
import collections
import glob
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, 'src')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import chess  # noqa: E402
from referee import FowBoard  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def exchanges(moves, frames):
    board = FowBoard()
    boards, captures = [], []
    for uci in moves:
        boards.append(board.copy(stack=False))
        move = board.parse_uci(uci)
        record = None
        if board.is_capture(move):
            square = move.to_square
            victim = board.piece_at(square)
            if victim is None:
                square = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
                victim = board.piece_at(square)
            record = (move.to_square, VALUE[victim.piece_type], move)
        captures.append(record)
        board.push(move)
    ply = 0
    while ply < len(moves):
        if not captures[ply]:
            ply += 1
            continue
        square, lost, move = captures[ply]
        taker = boards[ply].turn
        net, sign, end = -lost, 1, ply + 1
        while end < len(moves) and captures[end] and captures[end][0] == square:
            net += sign * captures[end][1]
            sign, end = -sign, end + 1
        if ply >= 1:
            side = 'black' if taker else 'white'
            view, truth = frames[ply - 1][side], frames[ply - 1]['board']
            before = boards[ply - 1]
            piece, target = before.piece_at(move.from_square), before.piece_at(square)
            stood = bool(piece and piece.color == taker and target and target.color != taker
                         and square in before.attacks(move.from_square)
                         and (piece.piece_type != chess.PAWN or chess.square_file(square) != chess.square_file(move.from_square)))
            yield dict(ply=ply, net=net, victim=not taker, seen=view[move.from_square] == truth[move.from_square], stood=stood)
        ply = end


def main():
    run = sys.argv[1]
    arms = set(sys.argv[2:])
    table = collections.defaultdict(lambda: collections.defaultdict(float))
    counts = collections.defaultdict(collections.Counter)
    base = collections.defaultdict(collections.Counter)
    games = collections.Counter()
    for row_path in glob.glob(f'{run}/games/*.row.json'):
        row = json.load(open(row_path))
        arm = row['arm']
        if arms and arm not in arms or row.get('infra'):
            continue
        stem = f"{arm}-{row['pair']:03d}-{row['color']}"
        try:
            metrics = [json.loads(line) for line in open(f'{run}/metrics/{stem}.candidate.jsonl') if line.startswith('{')]
            replay = json.load(gzip.open(f'{run}/games/{stem}.json.gz', 'rt'))
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        frames = replay['frames']
        moves = [f['move'] for f in frames[1:]]
        white = row['color'] == 'white'
        games[arm] += 1

        def search_for(ply):                      # the candidate's decision at this ply
            index = ply // 2 if white else (ply - 1) // 2
            return metrics[index] if 0 <= index < len(metrics) else None

        def label(m):
            if m is None or 'truthInBelief' not in m:
                return 'no report'
            if not m['truthInBelief']:
                return 'true board not in belief'
            return 'true board among search boards' if m.get('truthSampled') or m.get('truthAdded') else 'in belief, not among search boards'
        for m in metrics:
            base[arm][label(m)] += 1
        for e in exchanges(moves, frames):
            if e['victim'] != white or e['net'] >= 0:
                continue
            m = search_for(e['ply'] - 1)
            kind = ('unseen capturer' if not e['seen'] else 'seen capturer') + (', stood' if e['stood'] else ', walked in')
            table[arm][(kind, label(m))] -= e['net']
            counts[arm][(kind, label(m))] += 1
        if row['points'] == 0 and row['reason'] == 'King capturable':
            m = search_for(len(moves) - 1)
            counts[arm][('king lost', label(m))] += 1
    labels = ('true board among search boards', 'in belief, not among search boards', 'true board not in belief', 'no report')
    for arm in sorted(games):
        total = sum(base[arm].values())
        print(f'\n{arm}: {games[arm]} games; all searches: ' + ', '.join(f'{l} {100 * base[arm][l] / total:.0f}%' for l in labels if base[arm][l]))
        kinds = ('unseen capturer, walked in', 'unseen capturer, stood', 'seen capturer, walked in', 'seen capturer, stood')
        print(f"  {'pawns lost per game':30s}" + ''.join(f'{l[:34]:>36s}' for l in labels[:3]))
        for kind in kinds:
            print(f'  {kind:30s}' + ''.join(f'{table[arm][(kind, l)] / games[arm]:36.2f}' for l in labels[:3]))
        print(f"  {'all':30s}" + ''.join(f'{sum(table[arm][(k, l)] for k in kinds) / games[arm]:36.2f}' for l in labels[:3]))
        lost = sum(counts[arm][('king lost', l)] for l in labels)
        print(f"  king-losing moves: {lost}; " + ', '.join(f"{l} {counts[arm][('king lost', l)]}" for l in labels if counts[arm][('king lost', l)]))


if __name__ == '__main__':
    main()
