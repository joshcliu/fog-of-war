"""The supervisor must choose once even when replies cross a turn or a deadline."""
import unittest

from benchmarks.v6_provisional_search.handoff import Decision, Handoff, Turn


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.key = Turn(29, "history through White turn 29")
        self.arbiter = Handoff(self.key, 10., ["h3e6", "f4g5", "h3f5"], "h3e6")

    def test_full_reply_wins_either_order(self):
        for first in ("full", "provisional"):
            with self.subTest(first=first):
                turn = Handoff(self.key, 10., ["h3e6", "f4g5", "h3f5"], "h3e6")
                second = "provisional" if first == "full" else "full"
                moves = {"full": "h3f5", "provisional": "f4g5"}
                turn.receive(self.key, first, moves[first], 7.)
                turn.receive(self.key, second, moves[second], 8.)
                self.assertEqual(turn.tick(8.), Decision("full", "h3f5"))

    def test_timely_helper_survives_primary_timeout(self):
        self.assertTrue(self.arbiter.receive(self.key, "provisional", "f4g5", 9.))
        self.assertIsNone(self.arbiter.tick(9.))
        self.assertFalse(self.arbiter.receive(self.key, "full", "h3f5", 10.))
        self.assertEqual(self.arbiter.tick(10.), Decision("provisional", "f4g5"))
        self.assertFalse(self.arbiter.receive(self.key, "full", "h3f5", 11.))

    def test_old_history_or_current_illegal_reply_cannot_replace_standby(self):
        for key, move in [(Turn(28, self.key.history_digest), "f4g5"),
                          (Turn(29, "different history"), "f4g5"), (self.key, "a1a8")]:
            self.assertFalse(self.arbiter.receive(key, "provisional", move, 8.))
        self.assertEqual(self.arbiter.tick(10.), Decision("standby", "h3e6"))

    def test_late_first_reply_leaves_standby(self):
        self.assertFalse(self.arbiter.receive(self.key, "provisional", "f4g5", 10.001))
        self.assertEqual(self.arbiter.tick(10.1), Decision("standby", "h3e6"))

    def test_early_full_reply_can_be_sent_immediately(self):
        self.assertTrue(self.arbiter.receive(self.key, "full", "h3f5", 2.))
        self.assertEqual(self.arbiter.tick(2.), Decision("full", "h3f5"))
        self.assertFalse(self.arbiter.receive(self.key, "provisional", "f4g5", 3.))

