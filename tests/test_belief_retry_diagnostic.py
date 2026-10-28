from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from sketch5_belief_retry import gate

def row(repro=True,rescue=True):
    return dict(status='compared',shortDeadlineAllThree=repro,rescuedAllThree=rescue,oracleValid=True,
        successfulEnumerationParity=True,extendedTimingClean=True,dominanceViolation=False)

class GateTests(unittest.TestCase):
    def test_minimum_and_complete(self):
        self.assertFalse(gate([row()]*12)['passesGate'])
        self.assertFalse(gate([row()]*11+[{'status':'no_retry_deadline_reproduced'}]*25)['passesGate'])
        self.assertTrue(gate([row()]*12+[{'status':'prefix_empty'}]*24)['passesGate'])
    def test_rescue_threshold(self):
        self.assertTrue(gate([row()]*9+[row(rescue=False)]*3+[{'status':'prefix_empty'}]*24)['passesGate'])
        self.assertFalse(gate([row()]*8+[row(rescue=False)]*4+[{'status':'prefix_empty'}]*24)['passesGate'])
    def test_invalid_oracle_parity_timing_dominance(self):
        for key,value in [('oracleValid',False),('successfulEnumerationParity',False),('extendedTimingClean',False),('dominanceViolation',True)]:
            bad=row();bad[key]=value
            self.assertFalse(gate([row()]*35+[bad])['passesGate'])
    def test_nonreproducible_success_not_counted(self):
        self.assertEqual(gate([row(False,True)]*36)['rescuedHistories'],0)

if __name__=='__main__':unittest.main()
