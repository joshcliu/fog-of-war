import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from run_support_recovery_study import audit_support
from run_coverage_value_study import screen_passed,confirmation_passed


def metric():
    return dict(reliabilityFixes=True,beliefReady=True,beliefInvalid=False,
        beliefPendingOperations=0,depleted=False,fallback=False,beliefMaxRetrySeconds=.05,
        beliefRetryCount=1,beliefExtendedRetries=0,beliefResumptions=0,
        orthodoxTerminalLeafFallbacks=0,supportRecovery=True,
        supportJournalOperations=12,supportCommittedOperations=12,supportRecoveryLastSeconds=.3)


class SupportAuditTests(unittest.TestCase):
    def audit(self,m):return audit_support({'games':[{'metrics':[m]}]})
    def test_current_recovery(self):
        self.assertEqual(self.audit(metric())['decisions'],1)
    def test_stale_recovery_cannot_search(self):
        m=metric();m['supportCommittedOperations']=9
        with self.assertRaises(ValueError):self.audit(m)
        m.update(beliefReady=False,beliefInvalid=True,depleted=True,fallback=True,beliefPendingOperations=3)
        self.assertEqual(self.audit(m)['invalidDecisions'],1)
        m['fallback']=False
        with self.assertRaises(ValueError):self.audit(m)
    def test_resource_and_flag_errors(self):
        for key,value in [('supportRecovery',False),('supportRecoveryLastSeconds',1.251),('beliefExtendedRetries',1)]:
            m=metric();m[key]=value
            with self.assertRaises(ValueError):self.audit(m)
    def test_selection_requires_complete_clean_and_fresh_confirmation(self):
        s=dict(complete=True,games=24,clean=True,points=15)
        self.assertTrue(screen_passed(s))
        for k,v in [('complete',False),('games',22),('clean',False),('points',14.5)]:
            self.assertFalse(screen_passed({**s,k:v}))
        c=dict(complete=True,games=100,clean=True,points=60)
        self.assertTrue(confirmation_passed(c,[.51,.7]))
        self.assertFalse(confirmation_passed(c,[.5,.7]))
        self.assertFalse(confirmation_passed(c,None))

if __name__=='__main__':unittest.main()
