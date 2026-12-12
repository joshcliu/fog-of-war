#!/usr/bin/env python3
"""Replay cases from our own study games: decisions after which an unseen man won material at once.

  python blunder_cases.py COPIES MIN_LOSS MIN_VALUE RUN[:ARM,ARM...] [RUN...] > cases.jsonl      (summary on stderr)

A decision of the candidate is taken when the opponent's reply started an exchange on one square (the capture
and the immediate recaptures there) that cost the candidate MIN_LOSS points or more net, the capturing man
stood on a square the candidate could not see when it moved, the man lost was not a pawn and had not just been
promoted, and the candidate's own search valued the move it played at MIN_VALUE or more (from the game's
metrics file; -1 to 1 from its side), so that positions it already rated lost are left out. Each case replays
the candidate's private history up to that decision and asks the bot for the move (as walkin_cases.py). `safe`
lists every legal move except the one played in the game, so the replay's share of "unsafe" replies is the share
of repeats of the same move. Extra fields: `kind` (the man lost had just captured there, had just moved there,
or stood), `lostSquare`, `lost` (points net), `searchValue`, `arm`. Run next to referee.py.
"""
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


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
    copies, min_loss, min_value = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
    games = taken = 0
    kinds = {}
    for spec in sys.argv[4:]:
        run, _, arms = spec.partition(':')
        wanted = set(arms.split(',')) if arms else None
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            name = path.rsplit('/', 1)[1][:-len('.json.gz')]
            arm, _, color = name.rsplit('-', 2)
            if wanted and arm not in wanted:
                continue
            game = json.load(gzip.open(path, 'rt'))
            frames = game['frames']
            moves = [f['move'] for f in frames[1:]]
            ours = color == 'white'
            index = 0 if ours else 1
            metrics = lines(f'{run}/metrics/{name}.candidate.jsonl')
            games += 1
            board = FowBoard()
            fens, captures, promoted = [board.fen(en_passant='fen')], [], []
            for uci in moves:
                move = board.parse_uci(uci)
                victim = board.piece_at(move.to_square)
                captures.append((move.to_square, VALUE[victim.piece_type], move.from_square, victim.piece_type) if victim else None)
                promoted.append(bool(move.promotion))
                board.push(move)
                fens.append(board.fen(en_passant='fen'))
            ply = 0
            while ply < len(moves):
                if not captures[ply]:
                    ply += 1
                    continue
                square, lost, origin, kind = captures[ply]
                net, sign, end = -lost, 1, ply + 1
                while end < len(moves) and captures[end] and captures[end][0] == square:
                    net += sign * captures[end][1]
                    sign, end = -sign, end + 1
                started_by_opponent = (ply % 2 == 0) != ours
                if not started_by_opponent:
                    # Our own capture, taken back at once: our decision is the capture; the man lost is the capturer.
                    if ply + 1 >= end:
                        ply = end
                        continue
                    net, origin, kind = -net, captures[ply + 1][2], captures[ply + 1][3]
                    decision = ply
                else:
                    decision = ply - 1
                if decision >= 0 and kind not in (chess.PAWN, chess.KING) and -net >= min_loss and not promoted[decision]:
                    view, truth = frames[decision][color], frames[decision]['board']
                    turn = decision // 2
                    m = metrics[turn] if turn < len(metrics) else {}
                    value = m.get('kingValueSearched')
                    if view[origin] != truth[origin] and m.get('move') == moves[decision] and isinstance(value, (int, float)) and value >= min_value:
                        before = FowBoard(fens[decision])
                        played = before.parse_uci(moves[decision])
                        label = ('captured there' if before.piece_at(played.to_square) else 'moved there') if played.to_square == square else 'stood'
                        kinds[label] = kinds.get(label, 0) + 1
                        turns, truths = [], []
                        for k in range(index, decision + 1, 2):
                            views = [frames[k][color]] if k == 0 else [frames[k - 1][color], frames[k][color]]
                            turns.append(dict(views=views, bank=round(frames[k]['clocks'][index], 3), move=moves[k]))
                            truths.append(fens[k])
                        legal = [x.uci() for x in fow_moves(before)]
                        taken += 1
                        for copy in range(copies):
                            print(json.dumps(dict(id=f'{name}-{decision}-{copy}', set='blunder', arenaId=name, ply=decision, color=color, turns=turns, truths=truths,
                                                  safe=[x for x in legal if x != moves[decision]], legal=len(legal), recordedMove=moves[decision], fen=fens[decision],
                                                  kind=label, lostSquare=chess.square_name(square), lost=-net, searchValue=round(value, 4), arm=arm,
                                                  reply=moves[decision + 1:end])))
                ply = end
    print(f'{games} game sides read, {taken} cases: {kinds}', file=sys.stderr)


if __name__ == '__main__':
    main()
