"""Replay a two-turn private sighting alarm and grade incremental alerts after selection."""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmarks.v8_black_defense.tempo_audit import chess, read_games, referee


def alarms(view, move, memory, white_moves):
    # Conditional on the proposed legal move. Unknown squares block evidence
    # for a slider ray. No enemy board reconstruction enters the prediction.
    board = list(view)
    origin, dest = move.from_square, move.to_square
    actor = board[origin]
    assert actor in "pnbrqk"
    if actor == "p" and origin % 8 != dest % 8 and board[dest] == "-":
        board[dest+8] = "-"
    if actor == "k" and abs(dest-origin) == 2:
        rook = 63 if dest > origin else 56
        board[rook] = "-"
        board[(origin+dest)//2] = "r"
    board[origin] = "-"
    board[dest] = chess.piece_symbol(move.promotion) if move.promotion else actor
    king = board.index("k")
    occupied = sum(1 << i for i, cell in enumerate(board) if cell != "-")
    apparent = set()
    remembered = set()
    for sq, (piece, seen) in memory.items():
        visible = board[sq] == piece
        if not visible and (board[sq] != "?" or white_moves-seen > 2):
            continue
        if piece == "P":
            attack = chess.BB_PAWN_ATTACKS[chess.WHITE][sq]
        elif piece == "K":
            attack = chess.BB_KING_ATTACKS[sq]
        elif piece == "N":
            attack = chess.BB_KNIGHT_ATTACKS[sq]
        else:
            attack = 0
            if piece in "BQ":
                attack |= chess.BB_DIAG_ATTACKS[sq][occupied & chess.BB_DIAG_MASKS[sq]]
            if piece in "RQ":
                attack |= chess.BB_RANK_ATTACKS[sq][occupied & chess.BB_RANK_MASKS[sq]]
                attack |= chess.BB_FILE_ATTACKS[sq][occupied & chess.BB_FILE_MASKS[sq]]
        if attack & chess.BB_SQUARES[king]:
            (apparent if visible else remembered).add(sq)
    return apparent, remembered


def analyze(directory):
    counts = Counter()
    changed = []
    for index, game in read_games(directory):
        memory = {}
        board = referee.FowBoard()
        for i, frame in enumerate(game["frames"][:-1]):
            view = frame["black"]
            white_moves = (i+1)//2
            for sq, piece in enumerate(view):
                if piece in "PNBRQK":
                    memory[sq] = (piece, white_moves)
                elif piece != "?":
                    memory.pop(sq, None)
            move = chess.Move.from_uci(game["frames"][i+1]["move"])
            if board.turn == chess.WHITE:
                board.push(move)
                continue
            visible, hidden = alarms(view, move, memory, white_moves)
            board.push(move)
            actual = set(board.attackers(chess.WHITE, board.king(chess.BLACK)))
            assert visible <= actual
            counts["blackMoves"] += 1
            counts["kingExposed"] += bool(actual)
            counts["visibleAlerts"] += bool(visible)
            if hidden and not visible:
                counts["additionalAlerts"] += 1
                counts["additionalTrueExposures"] += bool(actual)
                counts["additionalCorrectAttacker"] += bool(actual & hidden)
                changed.append(dict(game=index, ply=i, move=move.uci(), suspects=sorted(hidden), attackers=sorted(actual)))
    return dict(counts=counts, additionalAlerts=changed)


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
