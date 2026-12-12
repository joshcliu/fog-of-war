"""Offline contract checks for shared seeds, equal work and incomplete branches."""
from copy import deepcopy
import unittest

from comparison import ARMS, COLORS, FAMILIES, REPEATS, checked_pair, seeds


class MatchedWorkTest(unittest.TestCase):
    def setUp(self):
        self.row = dict(pairedPreferred="a1b1", pairedAlternative="a1c1")
        self.receipts = {arm: dict(mode=arm, proposalSeed=17, complete=True, originKey="turn",
            proposalKey="root/actionpair/reply", proposal=dict(rootKey="root", moveA="a1b1",
            moveB="a1c1", reply="g8f6"), published=2, updates=8, move="a1b1",
            nodesBefore=120, nodesAfter=158, evaluatorCallsBefore=23, evaluatorCallsAfter=25, workMicros=420,
            resolvedBefore=[False, True], resolvedAfter=[arm == "paired", True])
            for arm in ARMS}

    def check(self, receipts):
        return checked_pair(receipts, self.row, 17, 2, 8)

    def test_equal_work_different_coverage(self):
        self.receipts["paired"]["move"] = "a1c1"
        result = self.check(self.receipts)
        self.assertTrue(result["changed"])
        self.assertEqual(result["completedCoverage"], {"independent": False, "paired": True})

    def test_attempts_do_not_count_as_published(self):
        self.receipts["independent"].update(published=1, attempts=2)
        with self.assertRaises(ValueError):
            self.check(self.receipts)

    def test_identical_proposal_required(self):
        self.receipts["paired"]["proposal"]["reply"] = "b8c6"
        with self.assertRaises(ValueError):
            self.check(self.receipts)

    def test_no_reversal_or_silent_missing_followup(self):
        self.receipts["paired"]["resolvedAfter"] = [True, False]
        with self.assertRaises(ValueError):
            self.check(self.receipts)

    def test_incomplete_budget_defaults_both_arms(self):
        receipts = deepcopy(self.receipts)
        receipts["paired"].update(complete=False, reason="bank", published=1, updates=0, move="a1c1")
        result = self.check(receipts)
        self.assertFalse(result["changed"])
        self.assertEqual(result["incomplete"], {"paired": "bank"})

    def test_role_matched_origins_and_independent_repeats(self):
        used = set()
        for pair in range(FAMILIES):
            self.assertEqual(seeds(pair, "white"), seeds(pair, "black")[::-1])
            for color in COLORS:
                for rep in range(REPEATS):
                    streams = seeds(pair, color, rep)
                    self.assertTrue(used.isdisjoint(streams))
                    used.update(streams)
        self.assertEqual(len(used), 2 * FAMILIES * len(COLORS) * REPEATS)


if __name__ == "__main__":
    unittest.main()
