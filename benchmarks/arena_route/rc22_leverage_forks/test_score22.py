"""Regression cases specific to shared actions, absent forks, and private seed arithmetic."""
import unittest
from support import COLORS, FAMILIES, REPEATS, arm_moves, streams
from score22 import final, PAIRS


class ScoringTests(unittest.TestCase):
    def test_earliest_disagreement_contributes_one_parent(self):
        rows=[]
        for i in range(FAMILIES):
            for c in COLORS:
                k=lambda a,b:f"{a}-{b}"
                contrasts={k(a,b):0. for a,b in PAIRS}
                events=[]
                if (i,c)==(0,"white"):
                    contrasts["targeted-stock"]=.5
                    events=[{"moves":{"targeted":"b1c3","independent":"b1c3","stock":"g1f3"}}]
                rows.append(dict(pair=i,color=c,events=events,counts={},totals={t:{} for t in contrasts},
                      baselinePoints=0.5,forkGames=2*REPEATS*len(events),contrasts=contrasts))
        r=final(rows)
        self.assertFalse(r["passed"])
        self.assertEqual(r["contrasts"]["targeted-independent"]["interval"],[0.,0.])
        self.assertEqual(r["contrasts"]["targeted-stock"]["mean"],.5/(2*FAMILIES))
        self.assertEqual(r["forkGames"],8)
        self.assertEqual(r["contrasts"]["targeted-stock"]["discordantGames"],1)

    def test_all_tail_rng_reservations_unique_and_disjoint(self):
        streams_used=set()
        origins=set()
        for i in range(FAMILIES):
            for c in COLORS:
                origins.update(streams(i,c))
                for seq in range(1,501):
                    for r in range(REPEATS):
                        for v in streams(i,c,seq,r):
                            self.assertNotIn(v,streams_used)
                            streams_used.add(v)
        self.assertTrue(origins.isdisjoint(streams_used))

    def test_stock_can_be_third_action(self):
        row={"move":"a2a3","pairedPreferred":"b2b3","pairedAlternative":"c2c3"}
        d={"answers":{"paired":{"move":"c2c3"},"independent":{"move":"b2b3"}},"incomplete":{}}
        self.assertEqual(arm_moves(d,row),{"stock":"a2a3","targeted":"c2c3","independent":"b2b3"})
        self.assertEqual(set(arm_moves({"incomplete":{"paired":"bank"}},row).values()),{"a2a3"})


if __name__=="__main__":
    unittest.main()
