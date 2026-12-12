"""Simulator-only auxiliary labels. Never import into the acting policy.

The model would predict these targets from PRIVATE history and a proposed action.
The true board is a label source, not an input feature or an inference-time guard.
Different hidden boards can yield different labels for identical private inputs.
"""
from pathlib import Path
import sys

import chess

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import FowBoard, fow_moves


def king_danger_targets(board, actions):
    """Return immediate own-king-loss labels for every supplied legal action.

Require the complete FOW action set, in caller-defined order, so an annotation
cannot silently add, remove, or reorder actor actions. Through-check castling
and pinned en passant follow FOW rules. Repetition/draw/material are not targets.
    """
    if not isinstance(board, FowBoard):
        raise TypeError('Labels require the course FOW simulator')
    actions = tuple(actions)
    if not actions or len(actions) != len(set(actions)):
        raise ValueError('Need unique nonempty actions')
    legal = {move.uci(): move for move in fow_moves(board)}
    if set(actions) != set(legal):
        raise ValueError('Labels must align with the complete actor legal-action set')
    if board.king(board.turn) is None or board.king(not board.turn) is None:
        raise ValueError('Expected both kings in a nonterminal training position')
    side = board.turn; labels = []
    for uci in actions:
        after = board.copy(stack=False); after.push(legal[uci])
        king = after.king(side)
        labels.append(int(king is None or after.is_attacked_by(not side, king)))
    return tuple(labels)
