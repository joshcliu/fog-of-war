"""Independent differential checks against the unmodified MIT rules oracle."""
import random
import time
import unittest
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from collections import Counter
from reference.belief import ExactBelief, BeliefLimit, key
from reference.native import NativeBelief, LIBRARY


@unittest.skipUnless(LIBRARY.exists(), 'run scripts/build_native.py')
class NativeTests(unittest.TestCase):
    def setUp(self):
        self.native = NativeBelief(True)

    def tearDown(self):
        self.native.close()

    def compare_board(self, board):
        views, successors = self.native.inspect(board)
        self.assertEqual(views, (observation(board, True), observation(board, False)), board.fen())
        expected = {}
        for move in fow_moves(board):
            child = board.copy()
            child.push(move)
            expected[move.uci()] = child.fen(en_passant='fen', promoted=True)
        self.assertEqual(successors, expected, board.fen())
        child_views = self.native.expand_views(board)
        self.assertEqual(set(child_views), set(expected))
        for uci, fen in expected.items():
            child = FowBoard(fen)
            self.assertEqual(child_views[uci], (observation(child, False), observation(child, True)))

    def test_special_rules(self):
        for fen in [
            chess.STARTING_FEN,
            'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
            'r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1',
            'k3r3/8/8/8/8/8/8/4K2R w K - 0 1',
            'k4r2/8/8/8/8/8/8/4K2R w K - 0 1',
            'k5r1/8/8/8/8/8/8/4K2R w K - 0 1',
            'k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
            '4k3/8/8/8/3Pp3/8/8/K3R3 b - d3 0 1',
            '1r2k3/P7/8/8/8/8/7p/4K1R1 w - - 0 1',
            '1r2k3/P7/8/8/8/8/7p/4K1R1 b - - 0 1',
            '4k3/8/8/8/8/8/4p3/4K2R~ w - - 99 20',
            '4k3/8/8/8/8/4p3/4P3/4K3 w - - 0 1',
        ]:
            with self.subTest(fen=fen):
                self.compare_board(FowBoard(fen))

    def test_reachable_positions_and_every_successor(self):
        # Biased toward surviving moves to cover middlegames and promotions,
        # but inspect *all* FoW moves including immediate losses at each state.
        rng = random.Random(8001)
        inspected = 0
        for _ in range(35):
            board = FowBoard()
            repetitions = Counter({position_key(board): 1})
            for _ in range(140):
                if outcome(board, repetitions):
                    break
                self.compare_board(board)
                inspected += 1
                safe = []
                for move in fow_moves(board):
                    board.push(move)
                    king = board.king(not board.turn)
                    if king is not None and not board.is_attacked_by(board.turn, king):
                        safe.append(move)
                    board.pop()
                if not safe:
                    break
                board.push(rng.choice(safe))
                repetitions[position_key(board)] += 1
        self.assertGreater(inspected, 1000)

    def test_complete_enumerated_sets_match_python(self):
        for side in (False, True):
            python = ExactBelief(side)
            native = NativeBelief(side)
            board = FowBoard()
            try:
                for uci in ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5', 'a7a6', 'b5c6', 'd7c6']:
                    view = observation(board, side)
                    python.observe(view)
                    native.observe(view)
                    self.assertEqual(set(python.positions), set(native.positions))
                    self.assertIn(key(board), set(native.positions))
                    if board.turn == side:
                        move = chess.Move.from_uci(uci)
                        python.record_move(move)
                        native.record_move(move)
                        self.assertEqual(set(python.positions), set(native.positions))
                    board.push_uci(uci)
                python.observe(observation(board, side))
                native.observe(observation(board, side))
                self.assertEqual(set(python.positions), set(native.positions))
            finally:
                native.close()

    def test_capacity_failure_is_transactional(self):
        native = NativeBelief(False, 1)
        try:
            board = FowBoard()
            native.observe(observation(board, False))
            before = set(native.positions)
            board.push_uci('e2e4')
            with self.assertRaises(BeliefLimit):
                native.observe(observation(board, False))
            self.assertEqual(set(native.positions), before)
        finally:
            native.close()

    def test_clone_preserves_pending_move_and_is_independent(self):
        board = FowBoard()
        self.native.observe(observation(board, True))
        move = chess.Move.from_uci('e2e4')
        self.native.record_move(move)
        clone = self.native.clone()
        try:
            before = set(self.native.positions)
            board.push(move)
            clone.observe(observation(board, True))
            board.push_uci('e7e5')
            clone.observe(observation(board, True))
            self.assertIn(key(board), set(clone.positions))
            self.assertEqual(set(self.native.positions), before)
            self.native.adopt(clone)
            self.assertIn(key(board), set(self.native.positions))
            self.assertIsNone(clone.handle)
        finally:
            clone.close()

    def test_uniform_sampling_without_replacement_and_exclusions(self):
        native = NativeBelief(False)
        try:
            board = FowBoard()
            native.observe(observation(board, False))
            board.push_uci('e2e4')
            native.observe(observation(board, False))
            all_keys = set(native.positions)
            excluded = {next(iter(all_keys))}
            hits = Counter()
            for seed in range(3000):
                picked = native.sample_unseen(2, random.Random(seed), excluded)
                keys = [key(b) for b in picked]
                self.assertEqual(len(set(keys)), 2)
                self.assertFalse(set(keys) & excluded)
                hits.update(keys)
            self.assertEqual(set(hits), all_keys - excluded)
            mean = sum(hits.values()) / len(hits)
            self.assertLess(max(abs(n - mean) for n in hits.values()), .25 * mean)
        finally:
            native.close()

    def test_deadline_keeps_previous_complete_set_then_can_retry(self):
        native = NativeBelief(False)
        board = FowBoard()
        native.observe(observation(board, False))
        with self.assertRaises(TimeoutError):
            native.observe(observation(board, False), seconds=0.)
        interrupted = False
        try:
            for uci in ['g1f3', 'g8f6', 'b1c3', 'b8c6', 'f3g1', 'f6g8',
                        'c3b1', 'c6b8', 'g1f3', 'g8f6']:
                mover = board.turn
                move = chess.Move.from_uci(uci)
                if not mover:
                    native.record_move(move)
                before = set(native.positions) if mover and len(native.positions) > 1024 else None
                board.push(move)
                view = observation(board, False)
                if before is not None:
                    with self.assertRaises(TimeoutError):
                        native.observe(view, seconds=1e-12)
                    self.assertEqual(set(native.positions), before)
                    native.observe(view)
                    self.assertIn(key(board), set(native.positions))
                    interrupted = True
                    break
                native.observe(view)
            self.assertTrue(interrupted, 'fixture must grow enough to exercise the native timer')
        finally:
            native.close()


if __name__ == '__main__':
    unittest.main()
