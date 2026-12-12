"""Distill defensive reply preferences and stratify replies by our next capture targets."""
from collections import defaultdict
import chess
import numpy as np

VALUES = np.array([0., 1., 3., 3., 5., 9., 10.])
END = ("loss", "draw", "win")


def exposure(board, side, fog):
    """How much of our material the seen enemy can currently attack.

    The caller supplies a bitboard of additional opaque squares, allowing the
    two extremes for unseen blockers to be computed on the same private board.
    """
    occupied = board.occupied | fog
    costs = []
    king_attacked = False
    for sq in chess.scan_forward(board.occupied_co[side]):
        attackers = board.attackers_mask(not side, sq, occupied)
        if not attackers:
            continue
        role = board.piece_type_at(sq)
        if role == chess.KING:
            king_attacked = True
            continue
        cost = VALUES[role]
        if board.attackers_mask(side, sq, occupied):
            attacker = min(VALUES[board.piece_type_at(s)] for s in chess.scan_forward(attackers))
            cost = max(0., cost-attacker)
        costs.append(cost)
    return np.array([float(king_attacked), max(costs,default=0.)/9, sum(costs)/18])


def action_features(view, previous, side, menu):
    """Use only the simulated defender's two observations and their legal menu."""
    board = chess.Board(None)
    board.turn = side
    fog = 0
    fresh = 0
    for sq, piece in enumerate(view):
        if piece == "?":
            fog |= chess.BB_SQUARES[sq]
        elif piece != "-":
            board.set_piece_at(sq, chess.Piece.from_symbol(piece))
            if piece.isupper() != side and previous[sq] != piece:
                fresh |= chess.BB_SQUARES[sq]
    board.castling_rights = chess.BB_CORNERS
    before = np.concatenate([exposure(board, side, opaque) for opaque in (0, fog)])
    features = []
    for move in menu:
        src, dst = move.from_square, move.to_square
        piece = board.piece_type_at(src)
        target = board.piece_type_at(dst)
        ep = (piece == chess.PAWN and target is None and
              chess.square_file(src) != chess.square_file(dst))
        board.ep_square = dst if ep else None
        capture_value = VALUES[chess.PAWN if ep else target or 0]
        board.push(move)
        changes = before - np.concatenate([exposure(board, side, opaque) for opaque in (0, fog)])
        threatened = bool(board.attackers_mask(not side, dst, board.occupied|fog))
        defended = bool(board.attackers_mask(side, dst, board.occupied|fog))
        board.pop()
        features.append([*changes, capture_value/9, float(bool(fresh & chess.BB_SQUARES[dst])),
                         float(bool(threatened and not defended))*VALUES[move.promotion or piece]/9,
                         float(bool(move.promotion))])
    return np.asarray(features)


def menu_key(board, points):
    """Square and role of each enemy piece capturable on our next turn."""
    if points is not None:
        return END[round(2*points)]
    captured = set()
    for move in board.generate_pseudo_legal_captures():
        square = move.to_square
        if board.is_en_passant(move):
            square += -8 if board.turn else 8
        captured.add(board.piece_at(square).symbol().lower()+chess.square_name(square))
    return ",".join(sorted(captured)) or "empty"


def representatives(keys, probabilities, draws):
    """Keep the frequent target sets separately and sample inside each stratum.

    The final stratum pools overflow groups. Each representative carries its
    stratum's probability divided by the count sampled in that stratum.
    """
    groups = defaultdict(list)
    for i, key in enumerate(keys):
        groups[key].append(i)
    mass = {k:float(probabilities[v].sum()) for k,v in groups.items()}
    order = sorted(groups,key=lambda k:(-mass[k],k))
    strata = [groups[k] for k in order[:len(draws)-1]]
    rest = [i for k in order[len(draws)-1:] for i in groups[k]]
    if rest:
        strata.append(rest)
    weights = [float(probabilities[s].sum()) for s in strata]
    counts = [1]*len(strata)
    for _ in range(len(draws)-len(strata)):
        j = max(range(len(strata)),key=lambda i:weights[i]/counts[i])
        counts[j] += 1
    used = 0
    result = []
    for indices,weight,n in zip(strata,weights,counts,strict=True):
        cdf = np.cumsum(probabilities[indices]/weight)
        cdf[-1] = 1.
        for slot in range(n):
            q = (slot + draws[used])/n
            i = indices[np.searchsorted(cdf,q,side="right")]
            result.append((i,weight/n))
            used += 1
    assert used == len(draws) and abs(sum(w for _,w in result)-1) < 1e-8
    return result
