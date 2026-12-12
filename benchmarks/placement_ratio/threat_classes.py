"""Keep each joint terminal-risk class at its original mass while ranking the boards inside it."""
from collections import defaultdict
import numpy as np
import chess
from referee import fow_moves


def consequences(board, move, white):
    board.push(move)
    try:
        king = board.king(white)
        enemy = board.king(not white)
        exposed = enemy is not None and (king is None or board.is_attacked_by(not white,king))
        valuables = board.occupied_co[white] & (board.rooks | board.queens)
        major = (not exposed and enemy is not None and
                 any(board.is_attacked_by(not white,s) for s in chess.scan_forward(valuables)))
        return bool(exposed), bool(major)
    finally:
        board.pop()


def signature_weights(boards, white, original, menu):
    groups = defaultdict(list)
    risks = np.full((len(boards),len(menu)),np.nan)
    majors = risks.copy()
    for i,board in enumerate(boards):
        legal = fow_moves(board)
        outputs = {m:consequences(board,m,white) for m in legal}
        key = tuple(sorted((m.uci(),exposed) for m,(exposed,_) in outputs.items()))
        groups[key].append(i)
        for j,m in enumerate(menu):
            if m in outputs:
                risks[i,j], majors[i,j] = outputs[m]
    weights=np.zeros(len(boards))
    for idx in groups.values():
        weights[idx] = len(idx)/len(boards) * original[idx]/original[idx].sum()
        assert abs(weights[idx].sum()-len(idx)/len(boards))<1e-12
    assert np.isclose(weights.sum(),1.) and (weights>0).all()
    return weights, risks, majors, len(groups)
