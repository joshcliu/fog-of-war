"""Simulator target contracts; no torch, policy inference or new played games."""
from collections import Counter
import unittest

import chess
from benchmarks.selfplay_foundation.danger_targets import king_danger_targets
from referee import FowBoard, fow_moves, observation, outcome, position_key


def targets(board):
    actions = tuple(sorted(move.uci() for move in fow_moves(board)))
    return dict(zip(actions, king_danger_targets(board, actions), strict=True))


class DangerTargetContracts(unittest.TestCase):
    def test_initial_position_and_no_mutation(self):
        board = FowBoard(); board.push_uci('e2e4'); board.push_uci('e7e5')
        before = board.fen(en_passant='fen'), tuple(board.move_stack)
        self.assertFalse(any(targets(board).values()))
        self.assertEqual((board.fen(en_passant='fen'), tuple(board.move_stack)), before)

    def test_visible_pawn_threat_and_capture_escape(self):
        board = FowBoard('r1b5/pp2k3/5P2/8/NP3P2/3P4/P6R/5KN1 b - - 0 21')
        result = targets(board)
        self.assertEqual(result['c8d7'], 1)
        self.assertEqual(result['e7f6'], 0)

    def test_through_check_castling_does_not_invent_orthodox_restriction(self):
        board = FowBoard('k4r2/8/8/8/8/8/8/4K2R w K - 0 1')
        self.assertTrue(board.is_attacked_by(False, chess.F1))
        self.assertEqual(targets(board)['e1g1'], 0)
        board = FowBoard('k5r1/8/8/8/8/8/8/4K2R w K - 0 1')
        self.assertEqual(targets(board)['e1g1'], 1)

    def test_pinned_en_passant_is_legal_but_dangerous(self):
        board = FowBoard('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 2')
        self.assertEqual(targets(board)['e5d6'], 1)

    def test_all_underpromotions_remain_distinct_actions(self):
        board = FowBoard('7k/P7/8/8/8/8/8/7K w - - 0 1')
        result = targets(board)
        self.assertEqual({m for m in result if m.startswith('a7a8')}, {'a7a8'+p for p in 'qrbn'})
        self.assertTrue(all(result['a7a8'+p] == 0 for p in 'qrbn'))

    def test_same_private_view_can_have_conflicting_hidden_labels(self):
        a = FowBoard('7k/8/8/8/8/2n5/8/K7 w - - 0 1')
        b = FowBoard('7k/8/8/8/3n4/8/8/K7 w - - 0 1')
        self.assertEqual(observation(a, True), observation(b, True))
        self.assertEqual(set(targets(a)), set(targets(b)))
        self.assertEqual(targets(a)['a1b1'], 1)
        self.assertEqual(targets(b)['a1b1'], 0)

    def test_action_order_and_bad_inputs(self):
        board = FowBoard(); actions = [m.uci() for m in fow_moves(board)]
        expected = dict(zip(actions, king_danger_targets(board, actions), strict=True))
        self.assertEqual(king_danger_targets(board, reversed(actions)), tuple(expected[a] for a in reversed(actions)))
        for bad in ([], actions[:-1], actions+[actions[0]], actions+['a1a8']):
            with self.assertRaises(ValueError): king_danger_targets(board, bad)
        with self.assertRaises(TypeError): king_danger_targets(chess.Board(), actions)

    def test_targets_match_referee_in_concrete_fog_positions(self):
        for fen in ('r1b5/pp2k3/5P2/8/NP3P2/3P4/P6R/5KN1 b - - 0 21',
                    'k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 2',
                    'k5r1/8/8/8/8/8/8/4K2R w K - 0 1'):
            board = FowBoard(fen)
            for uci, label in targets(board).items():
                after = board.copy(stack=False); after.push_uci(uci)
                terminal = outcome(after, Counter({position_key(after): 1}))
                self.assertEqual(label, int(terminal is not None and terminal[1] == 'King capturable'))


if __name__ == '__main__': unittest.main()
