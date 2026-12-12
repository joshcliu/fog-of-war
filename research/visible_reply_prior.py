"""Model opponent mistakes among replies whose immediate loss is not already visible."""
import numpy as np
from research.afterstate_geometry import projections, relations, certain_loss


def reply_weights(history, moves):
    """Take only this simulated player's fog history and its represented replies."""
    if not moves:
        raise ValueError("A choice requires at least one represented reply")
    _, anchors, _, after = projections(history,moves)
    visible_danger = certain_loss(relations(history,anchors,after))
    # Capturing the opposing king terminates first, even if our king is exposed.
    flip = 0 if history.white else 56
    capture_king = np.asarray([history.view[m.to_square ^ flip]==13 for m in moves])
    allowed = ~visible_danger | capture_king
    if not allowed.any():
        allowed = np.ones(len(moves),dtype=bool)
    return allowed / allowed.sum()
