import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from opponent_model.audit import fingerprint,gate,grouped,interval

class OpponentProposalTests(unittest.TestCase):
    def test_fingerprint(self):
        self.assertEqual(fingerprint('hello'),'a430d84680aabd0b')
    def test_family_weighting(self):
        rows=[{'family':1,'x':1}]*100+[{'family':2,'x':0}]
        self.assertEqual(grouped(rows,'x'),[1,0])
        self.assertEqual(interval([.2]*12),[.2,.2])
    def test_no_gate_on_prediction_alone(self):
        good=dict(complete=True,cases=24,informativeQueries=30,informativeFamilies=12,validFraction=1,
            proposalP95Seconds=.01,movePrediction={'relativeReduction':.1,'pairedDifference95':[-.4,-.1]},
            vsBaseline={'mean':.1,'paired95':[.02,.2]},vsUniformTracker={'paired95':[.01,.2]})
        self.assertTrue(gate(good))
        for key,value in [('complete',False),('cases',23),('informativeQueries',23),('informativeFamilies',5),
                          ('validFraction',.89),('proposalP95Seconds',.036),
                          ('vsBaseline',{'mean':.1,'paired95':[-.01,.2]}),
                          ('vsUniformTracker',{'paired95':[-.01,.2]})]:
            self.assertFalse(gate(dict(good,**{key:value})),key)
