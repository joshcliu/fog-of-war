import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from capture_history.audit import audit_capture,diagnostic_passed
class CaptureTests(unittest.TestCase):
 def test_scope_and_stale(self):
  m=dict(captureHistory=True,captureHistoryInferences=1,captureHistoryInferred=True,captureHistorySource=3,captureHistoryTarget=59,captureHistoryKind=3,captureHistoryApplied=True,captureHistoryChanged=True,fallback=True)
  self.assertEqual(audit_capture({'games':[{'metrics':[m]}]})['changedDecisions'],1)
  for k,v in [('fallback',False),('captureHistoryInferred',False),('captureHistoryKind',1)]:
   bad=dict(m);bad[k]=v
   with self.assertRaises(ValueError):audit_capture({'games':[{'metrics':[bad]}]})
 def test_gate(self):
  r=dict(complete=True,inferredHeldout=1,falseInferences=0,legalMismatches=0,missedSafeActions=0,developmentLocationPassed=True)
  self.assertTrue(diagnostic_passed(r))
  for k,v in [('complete',False),('inferredHeldout',0),('falseInferences',1),('legalMismatches',1),('missedSafeActions',1),('developmentLocationPassed',False)]:
   bad=dict(r);bad[k]=v;self.assertFalse(diagnostic_passed(bad))
