"""Exact shortcut for the existing king-escape horizon payoff."""
import time
from referee import fow_moves,observation
from benchmarks.checkpoint_rollouts.escape_policy import opponent_replies,points


def horizon(board, defender):
    # Official terminal priority: an immediately capturable king beats a draw.
    assert board.turn != defender
    king = board.king(defender)
    if king is None or board.is_attacked_by(board.turn,king):
        return 0.
    if board.halfmove_clock >= 100:
        return .5
    # A live position and a win because the opponent has no move both pay 1 here.
    return 1.


def responses(board, first, deadline):
    side=board.turn
    b=board.copy(stack=False)
    b.push_uci(first)
    end=points(b,side)
    if end is not None:
        return [(None,end)]*2
    prior_view=observation(b,side)
    replies=opponent_replies(b)
    branches={}
    for reply in dict.fromkeys(replies):
        b.push(reply)
        end=points(b,side)
        if end is not None:
            branches[reply]=(None,end)
        else:
            menu=sorted(fow_moves(b),key=lambda m:m.uci())
            key=prior_view, observation(b,side), tuple(m.uci() for m in menu)
            scores=[]
            for m in menu:
                if time.monotonic()>=deadline:
                    return None
                b.push(m)
                scores.append(horizon(b,side))
                b.pop()
            branches[reply]=(key,scores)
        b.pop()
    return [branches[r] for r in replies]
