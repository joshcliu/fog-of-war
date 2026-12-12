"""Private upper bound for the 50-move clock and a quiet move's effect on king escapes."""
import chess
from referee import FowBoard, fow_moves, observation, position_key


def can_reset(view, move, white):
    origin, target = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
    enemy = "pnbrqk" if white else "PNBRQK"
    return view[origin].lower() == "p" or view[target] in enemy


def quiet_upper(previous, current, white, own_action, upper):
    if own_action is not None:
        reset = can_reset(previous, own_action, white)
    else:
        ours = "PNBRQK" if white else "pnbrqk"
        pawn = "p" if white else "P"
        lost_piece = sum(s in ours for s in current) < sum(s in ours for s in previous)
        moved_pawn = any(a not in ("?",pawn) and b==pawn for a,b in zip(previous,current,strict=True))
        reset = lost_piece or moved_pawn
    return 0 if reset else upper + 1


def escape_destinations(board):
    """Count distinct legal king destinations where the king cannot be captured next."""
    side = board.turn
    king = board.king(side)
    escapes = set()
    for move in board.generate_pseudo_legal_moves(from_mask=chess.BB_SQUARES[king]):
        board.push(move)
        if board.king(not side) is None or not board.is_attacked_by(not side,board.king(side)):
            escapes.add(board.king(side))
        board.pop()
    return len(escapes)


def quiet_counts(board, moves):
    white = board.turn
    enemy = board.king(not white)
    if enemy is None or board.is_attacked_by(white,enemy):
        return None
    result = []
    for move in moves:
        if board.is_capture(move) or move.promotion:
            return None
        board.push(move)
        defended = not board.is_attacked_by(not white,board.king(white))
        quiet = not board.is_attacked_by(white,board.king(not white))
        count = escape_destinations(board) if defended and quiet else None
        board.pop()
        if count is None:
            return None
        result.append(count)
    return result


def measure(row, view, legal, choices):
    blocked = dict(measured=False,switch=False)
    guard = row.get("kingGuard") or {}
    n = guard.get("worlds",0)
    if (len(choices)!=2 or len(set(choices))!=2 or not set(choices)<=set(legal)
            or not guard.get("completed") or row["endpoint"]!=row["ply"]
            or (guard["endpoint"],guard["digest"])!=(row["endpoint"],row["digest"])
            or not n or any(guard["counts"].get(a)!=[n,0] for a in choices)
            or not 4<=len(row["roots"])<=32):
        return blocked
    moves = [chess.Move.from_uci(a) for a in choices]
    deltas = []
    keys = set()
    for fen in row["roots"]:
        board = FowBoard(fen)
        key = position_key(board)
        if key in keys or observation(board,board.turn)!=view:
            return blocked
        if {m.uci() for m in fow_moves(board)}!=set(legal):
            return blocked
        keys.add(key)
        counts = quiet_counts(board,moves)
        if counts is None:
            return blocked
        deltas.append(counts[0]-counts[1])
    gain = sum(deltas)/len(deltas)
    fraction = sum(d>=0 for d in deltas)/len(deltas)
    return dict(measured=True, switch=gain>=.75 and fraction>=.75,
                gain=gain, nonIncreasing=fraction, worlds=len(deltas))
