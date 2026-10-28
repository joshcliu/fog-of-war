import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from sketch5_belief_capture import gate

def row(**values):
    return {'source':{'turnRemainingAfterFailure':4},'shortDeadlineAllThree':True,
        'rescuedAllThree':True,'oracleValid':True,'successfulEnumerationParity':True,
        'extendedTimingClean':True,'dominanceViolation':False,**values}

class GateTests(unittest.TestCase):
    def test_complete_and_minimum(self):
        self.assertTrue(gate([row() for _ in range(12)],40,12,True)['passesMechanismGate'])
        self.assertFalse(gate([row() for _ in range(11)],40,11,True)['passesMechanismGate'])
        self.assertFalse(gate([row() for _ in range(12)],38,12,True)['passesMechanismGate'])
        self.assertFalse(gate([row() for _ in range(12)],40,13,True)['passesMechanismGate'])
    def test_rescue_rate(self):
        self.assertTrue(gate([row(rescuedAllThree=i<9) for i in range(12)],40,12,True)['passesMechanismGate'])
        self.assertFalse(gate([row(rescuedAllThree=i<8) for i in range(12)],40,12,True)['passesMechanismGate'])
    def test_clean_checks(self):
        for key,bad in [('oracleValid',False),('successfulEnumerationParity',False),('extendedTimingClean',False),('dominanceViolation',True)]:
            rows=[row() for _ in range(12)];rows[0][key]=bad
            self.assertFalse(gate(rows,40,12,True)['passesMechanismGate'])
        self.assertFalse(gate([row() for _ in range(12)],40,12,False)['passesMechanismGate'])
    def test_eligible_reproducibility(self):
        for bad in [row(shortDeadlineAllThree=False),row(source={'turnRemainingAfterFailure':1.49})]:
            self.assertFalse(gate([row() for _ in range(11)]+[bad],40,12,True)['passesMechanismGate'])

if __name__=='__main__':unittest.main()
