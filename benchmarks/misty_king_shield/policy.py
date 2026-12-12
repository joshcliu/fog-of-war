"""Preserve king-ray blockers when selecting quiet emergency moves.

An open ray reaching fog is a possible hidden attack, not a probability or proof
of danger. This isolated rule never changes legal moves or the healthy solver.
"""
import time

import chess

from benchmarks.misty_bridge.adapter import decode,infer_ep
from benchmarks.misty_resilience.emergency import choose as base_choose

DIRECTIONS=((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1))


def fog_rays(board,known,side):
    king=board.king(side)
    if king is None:raise ValueError('Missing own king')
    rays={}
    for df,dr in DIRECTIONS:
        f,r=chess.square_file(king)+df,chess.square_rank(king)+dr
        while 0<=f<8 and 0<=r<8:
            square=chess.square(f,r)
            if square not in known:
                rays[(df,dr)]=square;break
            if board.piece_at(square) is not None:break
            f+=df;r+=dr
    return rays


def quiet_nonking(board,move):
    return board.piece_type_at(move.from_square)!=chess.KING and not board.is_capture(move) and move.promotion is None


def choose(history,legal,recent=(),*,enabled=False,end,now=time.monotonic):
    original,report=base_choose(history,legal,recent,end=end,now=now)
    guard=dict(enabled=enabled,applied=False,completed=False,reason='disabled',before=original.uci(),after=original.uci(),features=[])
    report=dict(report,shieldGuard=guard)
    if not enabled:return original,report
    if report['reason']=='visible royal capture':guard.update(completed=True,reason='royal priority');return original,report
    if not report['completed'] or now()>=end:guard['reason']='incomplete or deadline';return original,report
    known,pieces=decode(history.current);board=chess.Board(None);board.set_piece_map(pieces)
    board.turn=history.side;board.castling_rights=history.rights;board.ep_square=infer_ep(history.previous,history.current,history.side)
    # Captures, promotions, castling and king moves keep the parent decision.
    # This hypothesis concerns development moves with no known material gain.
    if not quiet_nonking(board,original):guard.update(completed=True,reason='forcing or king move');return original,report
    before=fog_rays(board,known,history.side);features={}
    for move in sorted(legal,key=lambda m:m.uci()):
        if now()>=end:guard['reason']='projection deadline';return original,report
        if not quiet_nonking(board,move):continue
        after=board.copy(stack=False);after.push(move)
        rays=fog_rays(after,set(known)|{move.from_square,move.to_square},history.side)
        added={direction:square for direction,square in rays.items() if direction not in before}
        features[move.uci()]=added
        guard['features'].append(dict(move=move.uci(),newRays=[dict(direction=list(k),firstUnknown=chess.square_name(v)) for k,v in sorted(added.items())]))
    guard.update(completed=True,reason='no new ray')
    if not features[original.uci()]:return original,report
    scores={r['move']:r for r in report['scores']};original_rank=tuple(scores[original.uci()]['rank'][:2])
    alternatives=[m for m in legal if m.uci() in features and not features[m.uci()]
                  and tuple(scores[m.uci()]['rank'][:2])>=original_rank]
    if not alternatives:guard['reason']='no equal-visible-safety quiet alternative';return original,report
    # Preserve the parent's visible-danger tiers and its exact score/tie order.
    alternatives.sort(key=lambda m:m.uci())
    selected=max(alternatives,key=lambda m:tuple(scores[m.uci()]['rank']))
    guard.update(applied=True,reason='preserve shield on quiet move',after=selected.uci())
    return selected,report
