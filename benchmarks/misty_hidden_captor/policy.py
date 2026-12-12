"""One-turn, set-valued location knowledge after a hidden non-pawn capture.

An enemy occupies the vanished piece's square. Its type is a conservative set
consistent with private geometry, never a posterior or a guessed complete board.
"""
import time

import chess

from benchmarks.misty_bridge.adapter import decode, infer_ep
from benchmarks.misty_king_shield.policy import choose as parent_choose


class Expired(Exception):
    pass


def check(end, now):
    if now() >= end:
        raise Expired


def capture_types(piece, source, target, before):
    """Possible resulting types for this one normal capture; no castling/EP."""
    df = chess.square_file(target)-chess.square_file(source)
    dr = chess.square_rank(target)-chess.square_rank(source)
    kind = piece.piece_type
    if kind == chess.PAWN:
        if abs(df) != 1 or dr != (1 if piece.color else -1): return ()
        return (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) if chess.square_rank(target) in (0, 7) else (kind,)
    if kind == chess.KNIGHT:
        return (kind,) if sorted((abs(df), abs(dr))) == [1, 2] else ()
    if kind == chess.KING:
        return (kind,) if max(abs(df), abs(dr)) == 1 else ()
    diagonal = abs(df) == abs(dr) and df != 0
    straight = (df == 0) != (dr == 0)
    if not ((kind in (chess.BISHOP, chess.QUEEN) and diagonal)
            or (kind in (chess.ROOK, chess.QUEEN) and straight)): return ()
    if any(before[s] not in '?-' for s in chess.SquareSet(chess.between(source, target))): return ()
    return (kind,)


def infer(before, after, side, *, end=float('inf'), now=time.monotonic):
    check(end, now)
    if before is None: return None
    _, old = decode(before); _, new = decode(after)
    if any(p.color == side and old.get(s) != p for s, p in new.items()): return None
    lost = [s for s, p in old.items() if p.color == side and new.get(s) != p]
    if len(lost) != 1: return None
    target = lost[0]
    # Pawn disappearance could be en passant, so it is deliberately out of scope.
    if old[target].piece_type in (chess.PAWN, chess.KING) or after[target] != '?': return None
    changed = {s for s, (a, b) in enumerate(zip(before, after)) if a != '?' and b != '?' and a != b}
    possibilities = []
    for source in range(64):
        check(end, now)
        if source == target or before[source] == '-' or after[source] not in '?-': continue
        known_piece = old.get(source)
        if known_piece is not None and known_piece.color == side: continue
        if changed-{source, target}: continue
        kinds = (known_piece.piece_type,) if known_piece else range(1, 7)
        for kind in kinds:
            # A hidden pawn cannot occupy either promotion rank before moving.
            if kind == chess.PAWN and chess.square_rank(source) in (0, 7): continue
            for result in capture_types(chess.Piece(kind, not side), source, target, before):
                possibilities.append(dict(source=source, beforeType=kind, afterType=result))
    check(end, now)
    if not possibilities: return None
    return dict(square=target, squareName=chess.square_name(target),
                types=sorted({p['afterType'] for p in possibilities}), origins=possibilities,
                locationCertain=True, typeCertain=len({p['afterType'] for p in possibilities}) == 1,
                probability=None, expires='before next observation or own move',
                evidence='single vanished own non-pawn during opponent turn; normal capture destination')


def choose(history, legal, recent=(), *, enabled=False, end, now=time.monotonic):
    selected, parent = parent_choose(history, legal, recent, enabled=True, end=end, now=now)
    report = dict(enabled=enabled, completed=False, applied=False, fact=None,
                  before=selected.uci(), after=selected.uci(), reason='disabled', risks=[])
    output = dict(parent, hiddenCaptor=report)
    if not enabled: return selected, output
    if parent['reason'] == 'visible royal capture':
        report.update(completed=True, reason='royal priority'); return selected, output
    if not parent['completed'] or not parent['shieldGuard']['completed']:
        report['reason'] = 'incomplete parent'; return selected, output
    if history.ply <= 0 or (history.ply % 2 == 0) != history.side:
        report.update(completed=True, reason='not after opponent turn'); return selected, output
    try:
        fact = infer(history.previous, history.current, history.side, end=end, now=now)
        if fact is None:
            report.update(completed=True, reason='no hidden non-pawn capture'); return selected, output
        report['fact'] = fact
        _, pieces = decode(history.current)
        board = chess.Board(None); board.set_piece_map(pieces); board.turn = history.side
        board.castling_rights = history.rights
        board.ep_square = infer_ep(history.previous, history.current, history.side)
        # Legal actions remain those delivered by current private visibility.
        assert all(m.to_square != fact['square'] for m in legal)
        risks = {}
        for move in sorted(legal, key=lambda m: m.uci()):
            attacked_by = []
            for kind in fact['types']:
                check(end, now)
                projected = board.copy(stack=False)
                projected.set_piece_at(fact['square'], chess.Piece(kind, not history.side))
                projected.push(move)
                king = projected.king(history.side)
                if king is None or king in projected.attacks(fact['square']): attacked_by.append(kind)
            risks[move.uci()] = bool(attacked_by)
            report['risks'].append(dict(move=move.uci(), possibleCaptorTypesAttackingKing=attacked_by))
        check(end, now)
        report.update(completed=True, reason='selected move outside possible captor attacks')
        if not risks[selected.uci()]: return selected, output
        scores = {r['move']: tuple(r['rank']) for r in parent['scores']}
        visible_rank = scores[selected.uci()][:2]
        alternatives = [m for m in sorted(legal, key=lambda m: m.uci())
                        if not risks[m.uci()] and scores[m.uci()][:2] >= visible_rank]
        if not alternatives:
            report['reason'] = 'no no-worse-visible-safety alternative'; return selected, output
        best = max(alternatives, key=lambda m: scores[m.uci()])
        report.update(applied=True, after=best.uci(), reason='avoid possible attack from known captor location')
        return best, output
    except Expired:
        report.update(completed=False, reason='deadline; retained completed parent move')
        return selected, output
