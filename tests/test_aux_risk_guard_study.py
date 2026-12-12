import sys
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from run_aux_risk_guard_study import command_for, guard_audit


class RiskStudyTests(unittest.TestCase):
    def test_identical_parent_with_only_guard_difference(self):
        cmd=list(map(str,command_for(Path('/frozen'),Path('/out'),95001,'black',
                     dict(baseSeconds=5,incrementSeconds=.05))))
        self.assertEqual(cmd[cmd.index('--candidate-root')+1],cmd[cmd.index('--baseline-root')+1])
        candidate=[x.split('=',1)[1] for x in cmd if x.startswith('--candidate-arg=')]
        opponent=[x.split('=',1)[1] for x in cmd if x.startswith('--opponent-arg=')]
        self.assertEqual(candidate[:-2],opponent[4:])
        self.assertEqual(candidate[-2:],['--risk-guard','0.05'])
        self.assertEqual(opponent[:4],['--retained-worlds','4096','--recovery-checkpoints','0'])

    def test_override_must_match_move_and_reduce_risk(self):
        m=dict(riskAuditSeconds=.01,riskSampleSize=20,originalLossFraction=.3,
               guardedLossFraction=.26,riskOverride=True,move='a1a2',unguardedMove='a1b1')
        self.assertEqual(guard_audit([m],True)['overrides'],1)
        with self.assertRaises(ValueError):guard_audit([m],False)
        with self.assertRaises(ValueError):guard_audit([dict(m,guardedLossFraction=.4)],True)
        with self.assertRaises(ValueError):guard_audit([dict(m,move='a1b1')],True)
        with self.assertRaises(ValueError):guard_audit([dict(m,riskAuditAborted=True)],True)

    def test_audit_can_abort_without_override(self):
        self.assertEqual(guard_audit([dict(riskAuditSeconds=.03,riskAuditAborted=True)],True)['aborted'],1)


if __name__=='__main__':unittest.main()
