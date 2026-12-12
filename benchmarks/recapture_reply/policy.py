"""Compare three-ply material costs on boards available to the acting player."""
from collections import Counter, defaultdict
from dataclasses import dataclass

import chess
from referee import FowBoard, fow_moves, observation, outcome


VALUE = (0, 1, 3, 3, 5, 9, 0)
EMPTY_HISTORY = Counter()


def captured_square(board, move):
    if board.is_en_passant(move):
        return move.to_square + (-8 if board.turn else 8)
    return move.to_square if board.is_capture(move) else None


def material_gain(board, move):
    captured = captured_square(board, move)
    victim = VALUE[board.piece_type_at(captured)] if captured is not None else 0
    promotion = VALUE[move.promotion] - VALUE[chess.PAWN] if move.promotion else 0
    return victim + promotion


def moved_squares(board, move):
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        rook_file = 5 if board.is_kingside_castling(move) else 3
        return {move.to_square, chess.square(rook_file, rank)}
    return {move.to_square}


def result(board):
    # Three plies cannot repeat a position three times from a fresh root.
    # Archived private worlds omit the repetition history preceding the root.
    return outcome(board, EMPTY_HISTORY)


@dataclass
class Reply:
    world: int
    debt: int
    repayments: dict


def costs(roots, action):
    """Give the defender its most costly safe recapture in each retained world.

    Identical private histories must use the same countercapture. Abstention
    credits no recovered material. Scores are in pawns, measured from the root.
    """
    move = chess.Move.from_uci(action)
    groups = defaultdict(list)
    for index, fen in enumerate(roots):
        board = FowBoard(fen)
        ours = board.turn
        if move not in fow_moves(board):
            raise ValueError("Root move missing from legal actions")
        targets = moved_squares(board, move)
        earned = material_gain(board, move)
        board.push(move)
        if result(board):
            continue
        own_view = observation(board, ours)
        for answer in fow_moves(board):
            if captured_square(board, answer) not in targets:
                continue
            debt = material_gain(board, answer) - earned
            board.push(answer)
            if result(board) is None:
                view_key = (own_view, observation(board, ours))
                repayments = {}
                for pay in fow_moves(board):
                    if captured_square(board, pay) != answer.to_square:
                        continue
                    credit = material_gain(board, pay)
                    board.push(pay)
                    terminal = result(board)
                    board.pop()
                    if terminal is None or terminal[0] != ("0-1" if ours else "1-0"):
                        repayments[pay.uci()] = credit
                groups[view_key].append(Reply(index, debt, repayments))
            board.pop()

    liabilities = [0] * len(roots)
    direct_only = [0] * len(roots)
    conflicts = 0
    for group in groups.values():
        common = set(group[0].repayments).intersection(*(r.repayments for r in group[1:]))
        if any(set(r.repayments) != common for r in group):
            conflicts += 1
        # The common reply with greatest guaranteed credit, with a stable tie break.
        reply = min(common, key=lambda a: (-min(r.repayments[a] for r in group), a), default=None)
        for r in group:
            credit = r.repayments[reply] if reply else 0
            liabilities[r.world] = max(liabilities[r.world], r.debt-credit)
            direct_only[r.world] = max(direct_only[r.world], r.debt)
    return dict(sumPawns=sum(liabilities), hangingWorlds=sum(v>0 for v in liabilities),
                beforeCountercapture=sum(direct_only), worlds=len(roots),
                replyHistories=len(groups), conflictingMenus=conflicts)


def assess(row, offer):
    roots = list(dict.fromkeys(row.get("roots") or []))
    if not roots or offer["native"] != row["move"] or offer["ply"] != row["ply"]:
        raise ValueError("Misaligned private attack offer")
    views = {observation(b, b.turn) for b in (FowBoard(fen) for fen in roots)}
    if len(views) != 1 or len(roots) != offer["worlds"]:
        raise ValueError("Incompatible private roots")
    native = costs(roots, offer["native"])
    attack = costs(roots, offer["choice"])
    return dict(native=native, attack=attack, accept=attack["sumPawns"] <= native["sumPawns"])
