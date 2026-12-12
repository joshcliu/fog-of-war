from dataclasses import replace
import unittest

from benchmarks.v8_wide_white_sighting.reply_allocation import prioritize, ReplyRow


class ReplyAllocationTests(unittest.TestCase):
    def setUp(self):
        self.row = ReplyRow(("moved a rook",), "same sight", ("a1a3", "b5e8"),
                            .5, (.9, .1), (0., 1.))

    def test_indistinguishable_worlds_share_one_reply(self):
        opposite = replace(self.row, reply_values=(1., 0.))
        choice, = prioritize([self.row, opposite])
        self.assertEqual(choice["mass"], 1.)
        self.assertEqual(choice["challenge"], choice["likely"])
        self.assertAlmostEqual(choice["priority"], 0.)

    def test_private_sighting_can_make_an_unlikely_reply_worth_search(self):
        other = replace(self.row, observation="different sight", reply_values=(1., 0.))
        first, second = prioritize([other, self.row])
        self.assertEqual((first["likely"], first["challenge"]), ("a1a3", "b5e8"))
        self.assertAlmostEqual(first["priority"], .45)
        self.assertAlmostEqual(second["priority"], .05)
        self.assertEqual(prioritize([self.row, other]), [first, second])

    def test_zero_mass_has_no_vote_and_bad_probabilities_fail(self):
        self.assertEqual(prioritize([replace(self.row, mass=0)]), [])
        with self.assertRaises(ValueError):
            prioritize([replace(self.row, reply_prior=(.8, .8))])
