import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'benchmarks'))
from belief_preservation.audit import audit_metrics, eligible


class PreservationAuditTests(unittest.TestCase):
    def sample(self):
        return dict(preservationMode='exact', reductions=0, preservationProvenEmpty=False,
                    preservationPublished=True, preservationComplete=True, preservationOperations=2,
                    preservationGenerated=10, preservationYields=1, preservationArchivedEmissions=0,
                    preservationCapacityBlocked=False, preservationSeconds=.1, preservationStored=20,
                    depleted=False, positions=20, fallback=False, turnBudget=5, decisionSeconds=1)

    def test_stale_and_incomplete_search_rejected(self):
        self.assertEqual(audit_metrics([self.sample()], 'exact')['published'], 1)
        for key, value in [('preservationPublished', False), ('preservationComplete', False),
                           ('preservationProvenEmpty', True), ('reductions', 1),
                           ('preservationSeconds', 3), ('decisionSeconds', 6), ('depleted', True)]:
            row = self.sample();row[key] = value
            with self.assertRaises(ValueError):
                audit_metrics([row], 'exact')

    def test_backlog_subset_and_capacity_are_explicit(self):
        row = self.sample();row.update(preservationMode='backlog', preservationComplete=False,
                                      preservationCapacityBlocked=True)
        self.assertEqual(audit_metrics([row], 'backlog')['capacityStalls'], 1)
        row['positions'] = 1001
        with self.assertRaises(ValueError):
            audit_metrics([row], 'backlog')

    def test_gate_requires_all_cases(self):
        report = dict(complete=True, cases=12, published=30, decisions=36, errors=[], capacityStalls=0)
        self.assertTrue(eligible(report))
        for key, value in [('complete', False), ('cases', 11), ('published', 0),
                           ('errors', ['bad']), ('capacityStalls', 1)]:
            broken = dict(report);broken[key] = value
            self.assertFalse(eligible(broken))
