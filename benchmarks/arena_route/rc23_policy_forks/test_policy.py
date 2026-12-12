"""Check the policy-rival rules independently of the native fork receipts."""
import unittest
from support import rival, validate_policy_row


class RivalChecks(unittest.TestCase):
    def test_nonmodal_stock_draw_stays_the_anchor(self):
        row = {"move":"a2a3","pairedRawStrategy":{"a2a3":.1,"b2b3":.1,"c2c3":.8},
               "strategy":{"a2a3":.1,"b2b3":.9}}
        self.assertEqual(rival(row),"b2b3")

    def test_purified_zero_tie_prefers_raw_mass_then_lexical(self):
        row = {"move":"a2a3","pairedRawStrategy":{"a2a3":.5,"h2h3":.25,"g2g3":.25},
               "strategy":{"a2a3":1.}}
        self.assertEqual(rival(row),"g2g3")

    def test_no_rival_when_all_other_mass_is_zero(self):
        row = {"move":"a2a3","pairedRawStrategy":{"a2a3":1.,"b2b3":0.},
               "strategy":{"a2a3":1.},"policyRivalAvailable":False,"pairedMismatch":False}
        self.assertIsNone(validate_policy_row(row))


if __name__ == "__main__":
    unittest.main()
