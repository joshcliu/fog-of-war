import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
from incremental_recovery.audit import audit_incremental, diagnostic_passed


def metric():
    return dict(reliabilityFixes=True, beliefReady=True, beliefInvalid=False,
        beliefPendingOperations=0, depleted=False, fallback=False, beliefMaxRetrySeconds=.05,
        beliefRetryCount=1, beliefExtendedRetries=0, beliefResumptions=0,
        orthodoxTerminalLeafFallbacks=0, supportRecovery=True,
        supportJournalOperations=12, supportCommittedOperations=12, supportRecoveryLastSeconds=.3,
        supportRecoverySuccesses=1, supportCheckpointStates=10, incrementalRecovery=True,
        incrementalRecoveryEpisodeCalls=0, incrementalRecoveryActive=False,
        incrementalRecoveryInvariantFailures=0, incrementalRecoveryRetiredNodes=0,
        incrementalRecoveryCalls=2, incrementalRecoveryResumes=1,
        incrementalRecoveryResumedSuccesses=1, incrementalRecoveryChildren=20)


class IncrementalAuditTests(unittest.TestCase):
    def audit(self, m):
        return audit_incremental({'games': [{'metrics': [m]}]})
    def test_current_endpoint(self):
        self.assertEqual(self.audit(metric())['decisions'], 1)
        for key, value in [('supportCommittedOperations', 9), ('incrementalRecoveryActive', True),
                           ('incrementalRecoveryEpisodeCalls', 9), ('supportCheckpointStates', 2000001),
                           ('supportRecoveryLastSeconds', 1.251), ('incrementalRecovery', False)]:
            m = metric(); m[key] = value
            with self.assertRaises(ValueError): self.audit(m)
        for key, value in [('incrementalRecoveryInvariantFailures', 1),
                           ('incrementalRecoveryRetiredNodes', 1000001)]:
            m = metric(); m[key] = value
            with self.assertRaises(ValueError): self.audit(m)
    def test_partial_state_cannot_search(self):
        m = metric(); m.update(beliefReady=False, beliefInvalid=True, depleted=True,
            beliefPendingOperations=3, supportCommittedOperations=9, incrementalRecoveryActive=True)
        with self.assertRaises(ValueError): self.audit(m)
        m['fallback'] = True
        self.assertEqual(self.audit(m)['invalidDecisions'], 1)
    def test_diagnostic_requires_resumed_recovery_and_comparator_gain(self):
        def case(inc, restart, resumed):
            return {'clean': True, 'variants': {'restart': {'recoveries': restart},
                    'incremental': {'recoveries': inc, 'resumedSuccesses': resumed}}}
        cases = [case(1, 0, 1)] + [case(0, 0, 0) for _ in range(3)]
        self.assertTrue(diagnostic_passed(cases))
        self.assertFalse(diagnostic_passed(cases[:3]))
        self.assertFalse(diagnostic_passed([case(1, 0, 0)] + cases[1:]))
        self.assertFalse(diagnostic_passed([case(1, 1, 1)] + cases[1:]))
        cases[0]['clean'] = False
        self.assertFalse(diagnostic_passed(cases))

if __name__ == '__main__': unittest.main()
