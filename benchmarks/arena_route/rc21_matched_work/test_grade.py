import unittest

from comparison import ARMS, COLORS, FAMILIES
from grade import final


def fake_rows(gain, coverage):
    return [dict(pair=p,color=c,pointGain=gain,changed=bool(gain),complete=1,incomplete=0,
                 counts={"unavailableSnapshot":0},coverage={"independent":0,"paired":coverage},
                 points=dict.fromkeys(ARMS,0.), higherLowerTied=[0,0,0],cost={a:{} for a in ARMS},
                 fallbackTurns=dict.fromkeys(ARMS,0),minBank=dict.fromkeys(ARMS),forfeits=0)
            for p in range(FAMILIES) for c in COLORS]


class GradeTest(unittest.TestCase):
    def test_positive_terminal_gain_and_coverage_both_required(self):
        self.assertTrue(final(fake_rows(.5,1))["passed"])
        self.assertFalse(final(fake_rows(.5,0))["passed"])
        self.assertFalse(final(fake_rows(0.,1))["passed"])

    def test_single_family_chance_cannot_pass(self):
        rows=fake_rows(0.,1)
        rows[0]["pointGain"]=1.
        result=final(rows)
        self.assertEqual(result["pointGainPerGame"],1/64)
        self.assertFalse(result["passed"])

    def test_reject_duplicate_and_missing_game(self):
        rows=fake_rows(.5,1)
        rows[-1]=rows[-2]
        with self.assertRaises(ValueError):
            final(rows)
