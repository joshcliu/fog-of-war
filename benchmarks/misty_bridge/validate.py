"""Differential rules/visibility and observation-only adapter tests; no strength claim."""
from collections import Counter
import json
import random
import sys

from adapter import PrivateHistory, decode
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from fow_chess.rules import ChessRules
from fow_chess.visibility import visible_squares
from fow_chess.observation import observation_from_transition
from fow_chess.rust_health import require


def main():
    require(strict=True)
    rng = random.Random(96000)
    rules = ChessRules()
    counts = Counter()
    def inspect(board, histories, previous=None):
        for side in (chess.WHITE, chess.BLACK):
            text = observation(board, side)
            obs = histories[side].accept(text)
            expected_visible, pieces = decode(text)
            assert visible_squares(board, side) == expected_visible, ('visibility', board.fen(), side)
            if previous is not None:
                expected = observation_from_transition(previous, board, side)
                assert obs.visibility_mask == expected.visibility_mask
                assert obs.visible_pieces == expected.visible_pieces
                assert obs.own_capture_square == expected.own_capture_square
                # A hidden captured-square occupant is not supplied by MIT.
                # None is a weaker private constraint, never invented information.
                if obs.opp_capture_landing_square is not None:
                    assert obs.opp_capture_landing_square == expected.opp_capture_landing_square
            if side == board.turn:
                legal = set(fow_moves(board))
                actual = set(histories[side].legal_moves())
                assert actual == legal, ('private legal set', board.fen(), actual ^ legal)
                upstream = {rules.canonicalize_move(m, board) for m in rules.pseudo_legal_moves(board)}
                assert upstream == legal, ('upstream rules', board.fen(), upstream ^ legal)
            counts['privateObservations'] += 1
    # Special move positions exercise rights, checks, promotion and EP explicitly.
    fixtures = [
        ('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1', 'e1c1'),
        ('r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1', 'e8g8'),
        ('4k3/P7/8/8/8/8/7p/4K3 w - - 0 1', 'a7a8n'),
        ('4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1', 'd7d5'),
        ('4k3/8/8/8/4p3/8/3P4/4K3 w - - 0 1', 'd2d4'),
        ('4kr1r/8/8/8/8/8/8/R3K2R w KQk - 0 1', 'e1g1'),
    ]
    for fen, uci in fixtures:
        board = FowBoard(fen); histories = {s: PrivateHistory(s) for s in (True, False)}
        inspect(board, histories)
        old = board.copy(); move = chess.Move.from_uci(uci)
        assert move in fow_moves(board)
        board.push(move); inspect(board, histories, old)
        if any(board.generate_pseudo_legal_ep()):
            old = board.copy(); board.push(next(board.generate_pseudo_legal_ep()))
            inspect(board, histories, old); counts['enPassantCaptures'] += 1
    for game in range(100):
        board = FowBoard(); histories = {s: PrivateHistory(s) for s in (True, False)}
        repetitions = Counter({position_key(board): 1})
        inspect(board, histories)
        for ply in range(160):
            if outcome(board, repetitions):
                break
            old = board.copy(); move = rng.choice(fow_moves(board))
            board.push(move); repetitions[position_key(board)] += 1
            # MIT stops before sending a terminal frame. Test common live states.
            if outcome(board, repetitions):
                break
            inspect(board, histories, old)
        counts['randomGames'] += 1
    print(json.dumps(dict(passed=True, **counts)))


if __name__ == '__main__':
    main()
