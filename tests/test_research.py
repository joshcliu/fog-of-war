"""Clock exhaustion, transactional reduction and referee-aware repetition."""
from pathlib import Path
import random
import time
import unittest
from unittest.mock import patch
import chess
from referee import FowBoard, fow_moves, observation, position_key
from reference.search import repeated, repetition_key
from reference.belief import BeliefLimit, key
from reference.native import NativeBelief, LIBRARY
from research.bot import AdaptiveAgent
from research.recovery import Recovery


class RepetitionTests(unittest.TestCase):
    def test_pinned_en_passant_counts_for_fow_repetition(self):
        a = FowBoard('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')
        b = a.copy(); b.ep_square = None
        self.assertEqual(a._transposition_key(), b._transposition_key())
        self.assertNotEqual(position_key(a), position_key(b))
        self.assertNotEqual(repetition_key(a), repetition_key(b))

    def test_repeated_cycles_and_irreversible_reset(self):
        board = FowBoard()
        for move in ['g1f3', 'g8f6', 'f3g1', 'f6g8'] * 2:
            board.push_uci(move)
        self.assertTrue(repeated(board))
        board.push_uci('e2e4')
        self.assertFalse(repeated(board))


@unittest.skipUnless(LIBRARY.exists() and (LIBRARY.parent/'stockfish14').exists(), 'run make reference-setup')
class AdaptiveTests(unittest.TestCase):
    def test_depleted_agent_replays_deferred_move_and_both_views_before_search(self):
        bot = AdaptiveAgent(False, seconds=.02, worlds=4, rounds=2, parallel=False)
        bot.recovery.limit = 2
        board = FowBoard()
        try:
            bot.observe(observation(board, False))
            board.push_uci('e2e4')
            bot.observe(observation(board, False))
            bot.choose(180.)
            bot.recovery.save()
            bot.depleted = True
            bot.record_move(chess.Move.from_uci('d7d5'))
            board.push_uci('d7d5')
            after_own = observation(board, False)
            bot.observe(after_own)
            board.push_uci('e4d5')
            bot.observe(observation(board, False))
            move = bot.choose(180.)
            self.assertIn(key(board), set(bot.belief.positions))
            self.assertIn(move, fow_moves(board))
            self.assertFalse(bot.last_metrics['depleted'])
            self.assertFalse(bot.last_metrics['fallback'])
            self.assertEqual(bot.last_metrics['recoverySuccesses'], 1)
            self.assertEqual(bot.recovery.operations[-3:], [
                ('move', 'd7d5'),
                ('observe', after_own),
                ('observe', observation(board, False))])
        finally:
            bot.close()

    def test_recovery_replays_own_move_and_new_evidence_from_broad_checkpoint(self):
        belief = NativeBelief(False)
        recovery = Recovery(belief, random.Random(8))
        board = FowBoard()
        try:
            belief.observe(observation(board, False))
            board.push_uci('e2e4')
            belief.observe(observation(board, False))
            recovery.save()
            wrong = FowBoard()
            wrong.push_uci('e2e3')
            index = next(i for i, b in enumerate(belief.positions.values()) if key(b) == key(wrong))
            with patch.object(recovery.rng, 'sample', return_value=[index]):
                belief.retain_sample(1, recovery.rng)
            move = chess.Move.from_uci('d7d5')
            recovery.record('move', move.uci())
            belief.record_move(move)
            board.push(move)
            view = observation(board, False)
            recovery.record('observe', view)
            with self.assertRaisesRegex(RuntimeError, 'empty'):
                belief.observe(view)
            self.assertTrue(recovery.recover(time.perf_counter()+2., 100, max_attempts=1))
            self.assertIn(key(board), set(belief.positions))
            self.assertTrue(all(observation(b, False) == view for b in belief.positions.values()))
            self.assertEqual(recovery.successes, 1)
        finally:
            recovery.close()
            belief.close()

    def test_failed_recovery_is_transactional_and_deadline_is_respected(self):
        belief = NativeBelief(True)
        recovery = Recovery(belief, random.Random(1))
        try:
            belief.observe(observation(FowBoard(), True))
            recovery.save()
            recovery.record('observe', '?'*64)  # impossible: all our pieces are visible
            before = set(belief.positions)
            self.assertFalse(recovery.recover(time.perf_counter()+1., 64, max_attempts=2))
            self.assertEqual(recovery.last_attempts, 2)
            self.assertEqual(set(belief.positions), before)
            self.assertFalse(recovery.recover(time.perf_counter()-1., 64))
            self.assertEqual(recovery.last_attempts, 0)
        finally:
            recovery.close()
            belief.close()

    def test_requested_root_target_is_respected(self):
        bot = AdaptiveAgent(False, worlds=4, seconds=.02, rounds=2, parallel=False)
        board = FowBoard()
        try:
            bot.observe(observation(board, False))
            board.push_uci('e2e4')
            bot.observe(observation(board, False))
            bot.choose(180.)
            self.assertGreater(len(bot.belief.positions), 4)
            self.assertEqual(bot.last_metrics['rootWorlds'], 4)
        finally:
            bot.close()

    def test_clock_emergency_returns_legal_move_without_search(self):
        bot = AdaptiveAgent(True, seconds=5.)
        try:
            bot.observe(observation(FowBoard(), True))
            with patch.object(bot.search, 'solve', side_effect=AssertionError('must not search')):
                move = bot.choose(.02)
            self.assertIn(move, fow_moves(FowBoard()))
            self.assertTrue(bot.last_metrics['fallback'])
            self.assertIn('clock-emergency', bot.last_metrics['resourceEvents'])
        finally:
            bot.close()

    def test_capacity_reduction_replays_same_observation_and_is_logged(self):
        bot = AdaptiveAgent(False, seconds=.02, rounds=2, parallel=False)
        board = FowBoard()
        original = bot.belief.observe
        calls = []
        def fail_once(view, seconds=None):
            calls.append(view)
            if len(calls) == 2:
                raise BeliefLimit('injected resource pressure')
            return original(view, seconds)
        try:
            bot.observe(observation(board, False))
            board.push_uci('e2e4')
            enemy_view = observation(board, False)
            bot.observe(enemy_view)
            with patch.object(bot.belief, 'observe', side_effect=fail_once):
                move = bot.choose(180)
            self.assertEqual(calls[-2:], [enemy_view, enemy_view])
            self.assertTrue(bot.last_metrics['approximateBelief'])
            self.assertEqual(bot.last_metrics['reductions'], 1)
            self.assertIn(key(board), set(bot.belief.positions))
            self.assertIn(move, fow_moves(board))
        finally:
            bot.close()

    def test_deferred_own_move_and_two_views_keep_exact_belief(self):
        bot = AdaptiveAgent(True, seconds=.02, rounds=2, parallel=False)
        board = FowBoard()
        try:
            bot.observe(observation(board, True))
            move = bot.choose(180)
            bot.record_move(move)
            board.push(move)
            bot.observe(observation(board, True))
            board.push_uci('e7e5')
            bot.observe(observation(board, True))
            next_move = bot.choose(180)
            self.assertIn(key(board), set(bot.belief.positions))
            self.assertIn(next_move, fow_moves(board))
            self.assertFalse(bot.last_metrics['approximateBelief'])
        finally:
            bot.close()


if __name__ == '__main__':
    unittest.main()
