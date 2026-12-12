"""Condition native hypotheses on the actual own move and two private views.

This consumes no true-board replay. Root/node FENs are the engine's hypotheses.
It keeps history occurrences distinct even when their board positions match.
The returned current roots still need a resolving construction, not uniform
weighting together with counterfactual roots.
"""
from benchmarks.misty_blueprint_summary.summary import canonical_move


def equivalent(left,right):
    # The referee's repetition identity retains all FOW-capturable EP rights,
    # including captures exposing the king; irrelevant raw EP markers differ
    # across serializers. Also preserve counters for draw/clock semantics.
    from referee import position_key
    return (position_key(left),left.halfmove_clock,left.fullmove_number)==(
        position_key(right),right.halfmove_clock,right.fullmove_number)


def contracts():
    import chess
    from referee import FowBoard
    plain=FowBoard();plain.push_uci('a2a4')
    serialized=FowBoard(plain.fen(en_passant='xfen'))
    assert plain.ep_square != serialized.ep_square and equivalent(plain,serialized)
    # White may capture en passant even though it exposes the king to a rook.
    ep=FowBoard('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 2')
    assert ep.has_pseudo_legal_en_passant() and not ep.has_legal_en_passant()
    lost=ep.copy();lost.ep_square=None
    assert not equivalent(ep,lost)
    changed=plain.copy();changed.halfmove_clock+=1
    assert not equivalent(plain,changed)
    changed=plain.copy();changed.remove_piece_at(chess.B2)
    assert not equivalent(plain,changed)
    return dict(passed=True,irrelevantRawEpNormalized=True,
        capturableEpPreservedEvenInCheck=True,countersAndPiecesPreserved=True)


def condition(engine, roots, side, own_move, before, after_own, after_opponent):
    import chess
    from referee import FowBoard, fow_moves, observation
    if any(len(o)!=64 for o in (before,after_own,after_opponent)):
        raise ValueError('Private observations must be complete 64-square views')
    move=chess.Move.from_uci(own_move)
    current=[]; frontier=set(); own_matches=0; reply_candidates=0; normalized_ep=0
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
            if move not in fow_moves(board):raise ValueError('Invalid native own action')
            expected=board.copy();expected.push(move)
            if not equivalent(expected,FowBoard(engine.node_fen(child))):
                raise ValueError('Native/referee own transition differs')
            if observation(expected,side)!=after_own:continue
            for reply_key,nid in zip(ck,cn,strict=True):
                reply_candidates+=1
                reply=chess.Move(reply_key&63,(reply_key>>6)&63,promotion=((reply_key>>12)&7) or None)
                reply=canonical_move(reply,expected)
                if reply not in fow_moves(expected):raise ValueError('Invalid native reply')
                result=expected.copy();result.push(reply)
                hypothesis=FowBoard(engine.node_fen(nid))
                if not equivalent(result,hypothesis):
                    raise ValueError('Native/referee transition differs: '+repr({
                        'own':move.uci(),'reply':reply.uci(),
                        'referee':result.fen(en_passant='fen'),
                        'native':hypothesis.fen(en_passant='fen')}))
                normalized_ep+=int(result.ep_square!=hypothesis.ep_square)
                if observation(result,side)==after_opponent:current.append(nid)
    if len(set(current))!=len(current):raise ValueError('Repeated history occurrence')
    return dict(current=sorted(current),frontier=sorted(frontier),
                ownActionMatches=own_matches,expandedReplies=reply_candidates,
                equivalentRawEpDifferences=normalized_ep,
                usedRefereeTruth=False,positionDeduplication=False)
