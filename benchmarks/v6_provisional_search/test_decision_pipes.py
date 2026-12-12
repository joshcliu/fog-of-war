"""Read actual OS pipes, including short writes from a worker across a turn boundary."""
import json
import os
import time
import unittest

from benchmarks.v6_provisional_search.decision_pipes import DecisionPipes
from benchmarks.v6_provisional_search.handoff import Decision, Handoff, Turn


def frame(turn, move):
    return (json.dumps([turn.number, turn.history_digest, move]) + "\n").encode()


class PipeTests(unittest.TestCase):
    def setUp(self):
        full, self.full_write = os.pipe()
        helper, self.helper_write = os.pipe()
        self.fds = {full, self.full_write, helper, self.helper_write}
        self.addCleanup(self.close_pipes)
        self.pipes = DecisionPipes(full, helper)
        self.turn = Turn(29, "turn-29-private-history")

    def close_pipes(self):
        for fd in self.fds:
            os.close(fd)

    def choose(self, turn, seconds=0.03):
        handoff = Handoff(turn, time.monotonic() + seconds, ["h3e6", "f4g5", "h3f5"], "h3e6")
        return self.pipes.choose(handoff)

    def test_stalled_primary_partial_frame_and_two_successive_helper_moves(self):
        first = frame(self.turn, "h3f5")
        os.write(self.full_write, first[:-1])
        os.write(self.helper_write, frame(self.turn, "f4g5"))
        self.assertEqual(self.choose(self.turn), Decision("provisional", "f4g5"))
        second = Turn(30, "turn-30-after-actual-f4g5")
        os.write(self.full_write, first[-1:])
        os.write(self.helper_write, frame(second, "h3e6"))
        self.assertEqual(self.choose(second), Decision("provisional", "h3e6"))
        third = Turn(31, "turn-31-after-actual-h3e6")
        os.write(self.full_write, frame(third, "h3f5"))
        self.assertEqual(self.choose(third, 2), Decision("full", "h3f5"))

    def test_exit_mid_reply_leaves_legal_standby(self):
        os.write(self.helper_write, b"[29,")
        os.close(self.helper_write)
        self.fds.remove(self.helper_write)
        self.assertEqual(self.choose(self.turn), Decision("standby", "h3e6"))
        self.assertEqual(self.pipes.failures, {"provisional": "partial frame at EOF"})

    def test_wrong_transcript_in_same_turn_cannot_win(self):
        os.write(self.full_write, frame(Turn(29, "different path"), "h3f5"))
        os.write(self.helper_write, frame(self.turn, "f4g5"))
        self.assertEqual(self.choose(self.turn), Decision("provisional", "f4g5"))

    def test_overlong_helper_frame_is_retired_once(self):
        os.write(self.helper_write, b"x" * 1025)
        self.assertEqual(self.choose(self.turn), Decision("standby", "h3e6"))
        self.assertEqual(self.pipes.failures, {"provisional": "oversize partial decision frame"})
        second = Turn(30, "next private packet")
        os.write(self.full_write, frame(second, "h3f5"))
        self.assertEqual(self.choose(second, 2), Decision("full", "h3f5"))
