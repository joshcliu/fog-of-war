import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from run_reliability_repair_study import audit_reliability
from run_coverage_value_study import screen_passed,confirmation_passed

def metric(**values):
    return dict(reliabilityFixes=True,beliefReady=True,beliefInvalid=False,
        beliefPendingOperations=0,depleted=False,fallback=False,beliefMaxRetrySeconds=.1,
        beliefRetryCount=1,beliefExtendedRetries=0,beliefResumptions=0,
        orthodoxTerminalLeafFallbacks=0,**values)

class ReliabilityAuditTests(unittest.TestCase):
    def data(self,m):return {'games':[{'metrics':[m]}]}
    def test_stale_belief_cannot_search(self):
        m=metric();m.update(beliefReady=False,beliefPendingOperations=2)
        with self.assertRaises(ValueError):audit_reliability(self.data(m))
        m['fallback']=True
        self.assertEqual(audit_reliability(self.data(m))['deferredDecisions'],1)
    def test_invalid_support_and_retry_bounds(self):
        m=metric();m.update(beliefReady=False,beliefInvalid=True,depleted=True,fallback=True)
        self.assertEqual(audit_reliability(self.data(m))['invalidDecisions'],1)
        m['beliefMaxRetrySeconds']=.751
        with self.assertRaises(ValueError):audit_reliability(self.data(m))
    def test_rescue_has_to_be_used(self):
        m=metric(finalPolicyRescued=True)
        self.assertEqual(audit_reliability(self.data(m))['rescuedPolicies'],1)
        m['fallback']=True
        with self.assertRaises(ValueError):audit_reliability(self.data(m))
    def test_no_advancement_from_partial_or_dirty_games(self):
        s={'complete':True,'games':24,'clean':True,'points':15}
        self.assertTrue(screen_passed(s))
        for k,v in [('complete',False),('games',22),('clean',False),('points',14.5)]:
            self.assertFalse(screen_passed({**s,k:v}))
        c={'complete':True,'games':100,'clean':True,'points':60}
        self.assertTrue(confirmation_passed(c,[.51,.7]))
        self.assertFalse(confirmation_passed(c,[.5,.7]))
        self.assertFalse(confirmation_passed(c,None))

    def test_extended_retry_forbidden(self):
        m=metric()
        self.assertEqual(audit_reliability(self.data(m))['extendedRetryCalls'],0)
        m['beliefExtendedRetries']=1
        with self.assertRaises(ValueError):audit_reliability(self.data(m))

if __name__=='__main__':unittest.main()
