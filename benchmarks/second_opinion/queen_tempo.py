"""Propose a defended pawn attack on an inferred queen using actor-private root samples."""
import math
import chess


def analyze(board, move):
    side = board.turn
    piece = board.piece_at(move.from_square)
    if piece is None or piece.color != side or piece.piece_type != chess.PAWN:
        return False
    if chess.square_file(move.from_square) != chess.square_file(move.to_square) or board.piece_at(move.to_square):
        return False
    if not (chess.BB_PAWN_ATTACKS[side][move.to_square] & board.pieces_mask(chess.QUEEN, not side)):
        return False
    return bool(chess.BB_PAWN_ATTACKS[not side][move.to_square] & board.pieces_mask(chess.PAWN, side))


def threatens_queen(board, move):
    side=board.turn
    if board.piece_at(move.to_square)==chess.Piece(chess.QUEEN,not side):
        return True
    board.push(move)
    try:
        return bool(board.attacks_mask(move.to_square) & board.pieces_mask(chess.QUEEN,not side))
    finally:
        board.pop()


def propose(row):
    guard=row.get("kingGuard") or {}
    roots=row.get("roots") or []
    primary=row["move"]
    if (row["source"]!="search" or not guard.get("completed") or len(set(roots))<16
            or (guard.get("endpoint"),guard.get("digest"))!=(row["endpoint"],row["digest"])):
        return None
    values,counts=guard["values"],guard["counts"]
    if primary not in counts or not math.isfinite(values.get(primary, math.nan)):
        return None
    n,primary_risk=counts[primary]
    if n<=0:
        return None
    b=chess.Board(roots[0])
    selected=chess.Move.from_uci(primary)
    if threatens_queen(b,selected):
        return None
    candidates=[]
    for key,score in values.items():
        move=chess.Move.from_uci(key)
        if (key!=primary and math.isfinite(score) and score>=values[primary]-.20 and key in counts
                and counts[key][0]==n and counts[key][1]<=primary_risk and analyze(b,move)):
            candidates.append((key,move,score))
    if not candidates:
        return None
    for fen in dict.fromkeys(roots):
        board=chess.Board(fen)
        if board.turn!=b.turn or threatens_queen(board,selected):
            return None
        candidates=[c for c in candidates if analyze(board,c[1])]
        if not candidates:
            return None
    best=min(candidates,key=lambda c:(-c[2],c[0]))
    return dict(primary=primary,move=best[0],valueMargin=best[2]-values[primary],distinctRoots=len(set(roots)),
                guardWorlds=n,risk=[primary_risk,counts[best[0]][1]])
