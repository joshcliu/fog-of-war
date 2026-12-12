"""Small private-observation policy, adapted from native/adaptive.hpp.

Unknown squares remain unknown. This does not manufacture complete worlds or
claim that the absence of a visible attacker proves safety.
"""
from collections import Counter
import time

import chess

VALUES = {chess.PAWN: 1., chess.KNIGHT: 3.2, chess.BISHOP: 3.3,
          chess.ROOK: 5., chess.QUEEN: 9., chess.KING: 100.}


def positional(kind, square, side):
    f, r = chess.square_file(square), chess.square_rank(square)
    advance = r if side else 7-r
    center = 7-abs(3.5-f)-abs(3.5-r)
    if kind == chess.PAWN:
        return .06*advance+.035*center+.12*max(0, advance-3)
    if kind in (chess.KNIGHT, chess.BISHOP):
        return .08*center+.10*(advance > 0)
    if kind == chess.KING:
        return -.07*advance
    return .015*center


def attacks(board, square, color, known):
    """Visible attackers split by whether every intervening square is known.

    python-chess sees unknown squares as empty; use that only as an upper bound
    for attacks by VISIBLE pieces, then distinguish uncertain sliding rays.
    """
    certain, possible = [], []
    if square is None:
        return certain, possible
    for attacker in board.attackers(color, square):
        between = chess.SquareSet(chess.between(attacker, square))
        kind = board.piece_type_at(attacker)
        destination = certain if kind not in (chess.BISHOP, chess.ROOK, chess.QUEEN) or all(
            s in known for s in between) else possible
        destination.append(chess.square_name(attacker))
    return certain, possible


def choose(history, legal, recent=(), *, end, now=time.monotonic):
    """Complete one action at a time, retain its score across a soft deadline.

    A visible royal capture wins immediately, even if our king is attacked.
    Otherwise prefer avoiding certain king loss, then avoid uncertain visible
    rays, then the old native material/development/recapture/repetition score.
    """
    from benchmarks.misty_bridge.adapter import decode, infer_ep
    visible, pieces = decode(history.current)
    board = chess.Board(None)
    board.set_piece_map(pieces)
    board.turn = history.side
    board.castling_rights = history.rights
    board.ep_square = infer_ep(history.previous, history.current, history.side)
    recent = Counter(recent)
    ordered = sorted(legal, key=lambda m: m.uci())
    if not ordered:
        raise ValueError('Emergency policy requires current legal actions')
    # Even a fully expired call retains a legal action. Prioritize a directly
    # visible royal capture without a board evaluation or any hidden input.
    royal = [m for m in ordered if pieces.get(m.to_square) == chess.Piece(chess.KING, not history.side)]
    chosen = royal[0] if royal else ordered[0]
    rows, best = [], None
    if royal:
        return chosen, dict(reason='visible royal capture', completed=True,
                            evaluated=0, legal=len(ordered), scores=[])
    for move in ordered:
        if now() >= end:
            break
        moving = pieces[move.from_square]
        victim = pieces.get(move.to_square)
        ep, castle = board.is_en_passant(move), board.is_castling(move)
        after = board.copy(stack=False)
        after.push(move)
        known = set(visible) | {move.from_square, move.to_square}
        if ep:
            known.add(move.to_square + (-8 if history.side else 8))
        if castle:
            home = 0 if history.side else 56
            known.update((home+(7 if move.to_square > move.from_square else 0),
                          home+(5 if move.to_square > move.from_square else 3)))
        certain, possible = attacks(after, after.king(history.side), not history.side, known)
        material = VALUES[victim.piece_type] if victim and victim.color != history.side else 0.
        material += 1. if ep else 0.
        material += VALUES[move.promotion]-1. if move.promotion else 0.
        material += positional(moving.piece_type, move.to_square, history.side)-positional(
            moving.piece_type, move.from_square, history.side)
        material += .4 if castle else 0.
        threatened, uncertain = attacks(after, move.to_square, not history.side, known)
        defenders, _ = attacks(after, move.to_square, history.side, known)
        if threatened or uncertain:
            material -= VALUES[move.promotion or moving.piece_type]*(.25 if defenders else .8)
        enemy_king = after.king(not history.side)
        checking, _ = attacks(after, enemy_king, history.side, known)
        material += 1.2 if checking else 0.
        material -= .12*recent[move.uci()]
        rank = (after.king(history.side) is not None and not certain, not possible, material)
        if best is None or rank > best:
            chosen, best = move, rank
        rows.append(dict(move=move.uci(), certainKingAttackers=certain,
                         possibleVisibleKingAttackers=possible, score=material, rank=rank))
    return chosen, dict(reason='private native-derived policy', completed=len(rows)==len(ordered),
                        evaluated=len(rows), legal=len(ordered), scores=rows,
                        hiddenSafetyCertified=False)
