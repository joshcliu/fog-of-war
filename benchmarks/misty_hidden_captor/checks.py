"""Official-rule transition checks and concrete hidden-capture regression."""
import argparse
import json
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    p = argparse.ArgumentParser(); p.add_argument('--seed', type=int, required=True); a = p.parse_args()
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_king_shield.policy import choose as parent_choose
    from benchmarks.misty_hidden_captor import policy
    rng = random.Random(a.seed); checked = facts = 0
    for game in range(128):
        board = FowBoard()
        for ply in range(64):
            legal = list(fow_moves(board))
            if not legal or board.king(True) is None or board.king(False) is None: break
            observer = not board.turn; before = observation(board, observer)
            captures = [m for m in legal if board.is_capture(m)]
            move = rng.choice(captures if captures and rng.random() < .7 else legal)
            board.push(move); after = observation(board, observer)
            fact = policy.infer(before, after, observer)
            checked += 1
            if fact:
                piece = board.piece_at(fact['square'])
                assert piece and piece.color != observer and piece.piece_type in fact['types']
                assert after[fact['square']] == '?' and fact['locationCertain'] and fact['probability'] is None
                facts += 1
    assert checked >= 1000 and facts > 0

    # Queen takes a shielding knight while remaining invisible to Kg8.
    board = FowBoard('1Q2n1k1/8/8/7p/8/8/8/K7 w - - 0 1')
    before = observation(board, chess.BLACK); board.push_uci('b8e8')
    after = observation(board, chess.BLACK)
    h = PrivateHistory(chess.BLACK); h.accept(before); h.accept(after)
    legal = h.legal_moves(); assert set(legal) == set(fow_moves(board))
    parent, _ = parent_choose(h, legal, enabled=True, end=time.monotonic()+.02)
    off, _ = policy.choose(h, legal, enabled=False, end=time.monotonic()+.02)
    on, report = policy.choose(h, legal, enabled=True, end=time.monotonic()+.02)
    assert off == parent and on in legal and report['hiddenCaptor']['applied']
    assert report['hiddenCaptor']['fact']['square'] == chess.E8
    assert chess.QUEEN in report['hiddenCaptor']['fact']['types']
    def exposure(move):
        next_board = board.copy(stack=False); next_board.push(move)
        return any(m.to_square == next_board.king(chess.BLACK) for m in fow_moves(next_board))
    assert exposure(parent) and not exposure(on)
    with patch.object(policy, 'infer', side_effect=policy.Expired):
        expired, row = policy.choose(h, legal, enabled=True, end=time.monotonic()+.02)
    assert expired == parent and not row['hiddenCaptor']['applied'] and not row['hiddenCaptor']['completed']

    board = FowBoard('4k3/8/8/8/8/8/2p5/1N4K1 b - - 0 1')
    before = observation(board, True); board.push_uci('c2b1q')
    promoted = policy.infer(before, observation(board, True), True)
    assert promoted and chess.QUEEN in promoted['types'] and chess.PAWN not in promoted['types']
    board = FowBoard('4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1')
    before = observation(board, True); board.push_uci('d4e3')
    assert policy.infer(before, observation(board, True), True) is None
    print(json.dumps(dict(passed=True, transitions=checked, inferredFacts=facts,
        knownCapture=dict(before=parent.uci(), after=on.uci(), fact=report['hiddenCaptor']['fact']),
        promotionChecked=True, pawnEpExcluded=True, defaultOffParity=True, deadlineRetention=True,
        strengthEvidence=False)), flush=True)


if __name__ == '__main__': main()
