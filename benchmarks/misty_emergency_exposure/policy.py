"""Offline-only evasion of visibly certain emergency king loss.

Unseen attack origins are a geometric warning score, not posterior probability.
This module is not imported by any playing controller.
"""
import time

import chess
from benchmarks.misty_bridge.adapter import decode, infer_ep
from benchmarks.misty_resilience.emergency import attacks

DIRECTIONS = ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1))


class Expired(Exception):
    pass


def hidden_origins(board, known, side, check=lambda: None):
    """Unseen possible slider, knight, pawn or king source squares, deduplicated.

    Unknown squares may hold blockers in reality. Count each source as possible
    in some completion, stopping only at a known occupied square. No enemy
    inventory or history likelihood is assumed.
    """
    king = board.king(side)
    if king is None:
        raise ValueError('Missing own king')
    sources = set()
    file, rank = chess.square_file(king), chess.square_rank(king)
    for df, dr in DIRECTIONS:
        f, r = file+df, rank+dr
        while 0 <= f < 8 and 0 <= r < 8:
            check(); square = chess.square(f,r)
            if square in known and board.piece_at(square) is not None:
                break
            if square not in known:
                sources.add(square)
            f += df; r += dr
    leaps = ((-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1))
    for df, dr in leaps:
        check(); f,r = file+df,rank+dr
        if 0 <= f < 8 and 0 <= r < 8 and chess.square(f,r) not in known:
            sources.add(chess.square(f,r))
    # Pawn and adjacent-king sources are also covered by queen rays above;
    # explicitly include them so the feature's intended scope is clear.
    enemy = not side
    pawn_rank = rank-1 if enemy else rank+1
    if 1 <= pawn_rank <= 6:
        for f in (file-1,file+1):
            check()
            if 0 <= f < 8 and chess.square(f,pawn_rank) not in known:
                sources.add(chess.square(f,pawn_rank))
    return sorted(chess.square_name(square) for square in sources)


def choose(history, legal, original, *, enabled=False, end, now=time.monotonic):
    report = dict(enabled=enabled, completed=True, activated=False, changed=False,
                  original=original.uci(), selected=original.uci(),
                  firstKnownSafe=original.uci(), reason='disabled', actions=[],
                  hiddenSafetyCertified=False)
    if not enabled:
        return original, report
    if original not in legal:
        raise ValueError('Original action is outside the private legal set')

    def check():
        if now() >= end:
            raise Expired

    try:
        check()
        visible,pieces = decode(history.current)
        board = chess.Board(None); board.set_piece_map(pieces); board.turn=history.side
        board.castling_rights=history.rights
        board.ep_square=infer_ep(history.previous,history.current,history.side)
        if pieces.get(original.to_square) == chess.Piece(chess.KING,not history.side):
            report['reason']='preserve immediate royal capture'; return original,report

        def project(move):
            check(); after=board.copy(stack=False)
            ep,castle=board.is_en_passant(move),board.is_castling(move)
            after.push(move)
            known=set(visible)|{move.from_square,move.to_square}
            if ep:
                known.add(move.to_square+(-8 if history.side else 8))
            if castle:
                home=0 if history.side else 56
                known.update((home+(7 if move.to_square>move.from_square else 0),
                              home+(5 if move.to_square>move.from_square else 3)))
            king=after.king(history.side)
            if king is None:raise ValueError('Legal move removed own king')
            certain,possible=attacks(after,king,not history.side,known)
            return dict(move=move.uci(),certain=certain,possible=possible,
                        hiddenOrigins=hidden_origins(after,known,history.side,check))

        original_row=project(original)
        report['actions'].append(original_row)
        if not original_row['certain']:
            report['reason']='no visibly certain loss; retain original'; return original,report
        report['activated']=True
        alternatives=[]
        for move in sorted(legal,key=lambda m:m.uci()):
            check()
            if move == original:continue
            if pieces.get(move.to_square) == chess.Piece(chess.KING,not history.side):
                report.update(selected=move.uci(),firstKnownSafe=move.uci(),changed=True,
                              reason='visible royal capture');return move,report
            row=project(move); report['actions'].append(row)
            if not row['certain']:alternatives.append(row)
        check()
        if not alternatives:
            report['reason']='no alternative without certain visible attack';return original,report
        # Same visible-safety tier in both selectors; only unseen geometry differs.
        baseline=min(alternatives,key=lambda row:(bool(row['possible']),row['move']))
        selected=min(alternatives,key=lambda row:(bool(row['possible']),len(row['hiddenOrigins']),row['move']))
        report.update(firstKnownSafe=baseline['move'],selected=selected['move'],changed=True,
                      reason='minimize unseen attack origins after certain-loss trigger')
        return chess.Move.from_uci(selected['move']),report
    except Expired:
        report.update(completed=False,activated=False,changed=False,selected=original.uci(),
                      firstKnownSafe=original.uci(),reason='deadline; retain original')
        return original,report
