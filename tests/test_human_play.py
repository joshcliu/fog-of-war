"""Private view, legality, stale-click and clock checks for the human adapter."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('human_play', ROOT / 'scripts/play.py')
play = importlib.util.module_from_spec(spec)
spec.loader.exec_module(play)


class FakeBot:
    def __init__(self, argv, side, base, inc):
        self.side, self.seen, self.closed = side, [], False
    def observe(self, view, ply):
        self.seen.append((view, ply))
    def move(self, remaining):
        return ('e2e4' if self.side else 'e7e5'), .01
    def close(self):
        self.closed = True


class HumanPlayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.games = []
    def tearDown(self):
        for game in self.games:
            if game.worker:
                game.worker.join(2)
            game.close()
        self.tmp.cleanup()
    def game(self, **kwargs):
        g = play.Game([], Path(self.tmp.name), bot_factory=FakeBot, **kwargs)
        self.games.append(g)
        return g
    def test_initial_snapshot_exposes_no_hidden_board_or_metrics(self):
        g = self.game()
        s = g.snapshot()
        self.assertNotIn('board', s)
        self.assertNotIn('revealedBoard', s)
        self.assertNotIn('metrics', s)
        self.assertEqual(s['view'][56:64], '?' * 8)
        self.assertEqual(len(s['moves']), 20)
        self.assertTrue(g.bot.seen[0][0].startswith('?' * 16))
    def test_engine_gets_both_private_observations_and_opponent_move_hidden(self):
        g = self.game()
        g.move('e2e4', 0)
        g.worker.join(2)
        s = g.snapshot()
        self.assertEqual(s['ply'], 2)
        self.assertTrue(s['yourTurn'])
        self.assertEqual(s['history'][0]['move'], 'e2e4')
        self.assertIsNone(s['history'][1]['move'])
        self.assertEqual([ply for _, ply in g.bot.seen], [0, 1, 2])
        self.assertTrue(all(len(view) == 64 for view, _ in g.bot.seen))
    def test_illegal_and_stale_moves_do_not_change_board(self):
        g = self.game()
        for move, ply in [('e2e5', 0), ('e2e4', 1)]:
            with self.assertRaises(ValueError):
                g.move(move, ply)
        self.assertEqual(g.snapshot()['ply'], 0)
    def test_human_black_orientation_and_first_bot_move(self):
        g = self.game(side='black')
        g.worker.join(2)
        s = g.snapshot()
        self.assertTrue(s['yourTurn'])
        self.assertEqual(s['side'], 'black')
        self.assertIsNone(s['history'][0]['move'])
        self.assertIn('e7e5', s['moves'])
    def test_clock_timeout_and_practice_are_different(self):
        timed = self.game(timed=True)
        practice = self.game(timed=False)
        timed.started = practice.started = time.monotonic() - 200
        self.assertEqual(timed.snapshot()['result'], '0-1')
        self.assertEqual(practice.snapshot()['result'], '*')
    def test_resignation_unlocks_only_finished_replay(self):
        g = self.game()
        self.assertFalse(g.path.exists())
        g.resign()
        self.assertEqual(g.snapshot()['result'], '0-1')
        self.assertEqual(len(g.snapshot()['revealedBoard']), 64)
        self.assertTrue(json.loads(g.path.read_text())['meta']['host'] == 'Mac')
    def test_official_king_capturable_outcome(self):
        g = self.game()
        g.board = play.FowBoard('4k3/8/8/8/8/8/4r3/R3K3 w - - 0 1')
        g.repetitions = Counter({play.position_key(g.board): 1})
        g.move('a1a2', 0)
        self.assertEqual(g.snapshot()['result'], '0-1')
        self.assertEqual(g.reason, 'King capturable')


if __name__ == '__main__':
    unittest.main()
