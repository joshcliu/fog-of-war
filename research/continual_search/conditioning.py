"""Condition native hypotheses on the actual own move and two private views.

This consumes no true-board replay. Root/node FENs are the engine's hypotheses.
It keeps history occurrences distinct even when their board positions match.
The returned current roots still need a resolving construction, not uniform
weighting together with counterfactual roots.
"""
from benchmarks.misty_blueprint_summary.summary import canonical_move


def condition(engine, roots, side, own_move, before, after_own, after_opponent):
    import chess
    from referee import FowBoard, fow_moves, observation
    if any(len(o)!=64 for o in (before,after_own,after_opponent)):
        raise ValueError('Private observations must be complete 64-square views')
    move=chess.Move.from_uci(own_move)
    current=[]; frontier=set(); own_matches=0; reply_candidates=0
    for root in roots:
        board=FowBoard(engine.node_fen(root))
        if board.turn != side or observation(board,side)!=before:
            raise ValueError('Supplied current root contradicts prior private view')
        keys,children=engine.node_children(root)
        for key,child in zip(keys,children,strict=True):
            ck,cn=engine.node_children(child)
            frontier.update(cn)
            action=chess.Move(key&63,(key>>6)&63,promotion=((key>>12)&7) or None)
            if canonical_move(action,board)!=move:continue
            own_matches+=1
            expected=board.copy();expected.push(move)
            if observation(expected,side)!=after_own:continue
            for reply_key,nid in zip(ck,cn,strict=True):
                reply_candidates+=1
                reply=chess.Move(reply_key&63,(reply_key>>6)&63,promotion=((reply_key>>12)&7) or None)
                reply=canonical_move(reply,expected)
                if reply not in fow_moves(expected):raise ValueError('Invalid native reply')
                result=expected.copy();result.push(reply)
                hypothesis=FowBoard(engine.node_fen(nid))
                # FEN clocks/EP serialization may differ; compare full piece,
                # turn and own-action state explicitly, never deduplicate by it.
                if (result.board_fen(),result.turn,result.castling_rights,result.ep_square)!=(
                    hypothesis.board_fen(),hypothesis.turn,hypothesis.castling_rights,hypothesis.ep_square):
                    raise ValueError('Native/referee transition differs')
                if observation(result,side)==after_opponent:current.append(nid)
    if len(set(current))!=len(current):raise ValueError('Repeated history occurrence')
    return dict(current=sorted(current),frontier=sorted(frontier),
                ownActionMatches=own_matches,expandedReplies=reply_candidates,
                usedRefereeTruth=False,positionDeduplication=False)
