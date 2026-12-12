"""Exact private-view selection over existing native history occurrences."""


def condition(engine, roots, side, own_move, before, after_own, after_opponent):
    import chess
    move=chess.Move.from_uci(own_move)
    key=move.from_square | move.to_square<<6 | (move.promotion or 0)<<12
    current,frontier,matches,replies=engine.continual_condition(
        roots,side,key,before,after_own,after_opponent)
    return dict(current=current,frontier=frontier,ownActionMatches=matches,
                expandedReplies=replies,usedRefereeTruth=False,positionDeduplication=False)
