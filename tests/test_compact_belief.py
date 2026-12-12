import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'benchmarks'))
from compact_belief.audit import audit_metrics, eligible


class CompactAuditTests(unittest.TestCase):
    def sample(self):
        return dict(compactMode='abstract-search', fallback=True, compactPlies=20,
                    decisionSeconds=.9, turnBudget=5, compactMainBeliefModified=False,
                    compactHistoricalValidityClaim=False, compactSeconds=.7, compactBudget=1,
                    compactSafeActions=1, compactChosenSafe=True, compactEvaluatedOrdinary=3,
                    compactOrdinary=5, compactEvaluatedStress=1, compactStress=2, compactInterrupted=True)

    def test_atomic_scope_and_deadlines(self):
        self.assertEqual(audit_metrics([self.sample()])['abstractSearch'], 1)
        for key, value in [('fallback', False), ('compactEvaluatedOrdinary', 0),
                           ('compactSeconds', 3), ('compactChosenSafe', False),
                           ('compactMainBeliefModified', True), ('compactHistoricalValidityClaim', True),
                           ('compactOrdinary', 65), ('decisionSeconds', 6)]:
            broken = self.sample();broken[key] = value
            with self.assertRaises(ValueError):
                audit_metrics([broken])

    def test_knowledge_only_is_explicit(self):
        row = self.sample();row.update(compactMode='knowledge-only', compactEvaluatedOrdinary=0)
        self.assertEqual(audit_metrics([row])['knowledgeOnly'], 1)

    def test_gate_requires_coverage_and_authentic_history(self):
        report = dict(complete=True, cases=16, errors=[], solveDecisions=40,
                      evaluatedDecisions=20, authenticEvaluated=1)
        self.assertTrue(eligible(report))
        for key, value in [('complete', False), ('cases', 15), ('evaluatedDecisions', 19),
                           ('authenticEvaluated', 0), ('errors', ['integrity'])]:
            self.assertFalse(eligible(dict(report, **{key: value})))
