"""Estimate move values across sampled private worlds using broad and deep evaluations."""
from collections import Counter
import math

import chess
import numpy as np
from referee import position_key
from research.observation_planner import terminal


MATERIAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def cheap_value(board, action):
    side = board.turn
    child = board.copy(stack=False)
    child.push_uci(action)
    result = terminal(child, side, Counter({position_key(child): 1}))
    if result is not None:
        return result
    balance = sum(value * (len(child.pieces(piece, side)) - len(child.pieces(piece, not side)))
                  for piece, value in MATERIAL.items())
    targets = (1 if child.is_en_passant(move) else MATERIAL[child.piece_type_at(move.to_square)]
               for move in child.generate_pseudo_legal_captures())
    return math.tanh((balance - max(targets, default=0)) / 6)


def deep_value(simulator, board, action, quantile):
    reply = simulator.observe_reply(board, action, quantile)
    if reply.terminal is not None:
        return reply.terminal
    return reply.values[reply.prior_move]


def estimates(cheap_mean, sampled_cheap, sampled_deep):
    """Inputs share the action order and the two samples use exactly the same worlds."""
    if sampled_deep.shape != sampled_cheap.shape or sampled_deep.ndim != 2 or not len(sampled_deep):
        raise ValueError("Expected matching nonempty world-by-action matrices")
    if cheap_mean.shape != (sampled_deep.shape[1],):
        raise ValueError("The broad scan must cover the sampled actions")
    return cheap_mean + np.mean(sampled_deep - sampled_cheap, axis=0)
