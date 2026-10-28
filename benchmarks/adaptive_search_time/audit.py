"""Checks clock allocation and inherited private-policy integrity, not playing strength."""
import math
from anytime_search.audit import audit_metrics as anytime_audit, work_summary


def audit_metrics(rows):
    anytime_audit(rows)
    for m in rows:
        if not m.get('adaptiveSearchTime') or m.get('clockHorizonMoves') != 60:
            raise ValueError('Adaptive clock flag missing')
        remaining, increment = m['clockAtPrompt'], m['clockIncrementSeconds']
        reserve = min(.35, max(.015, .15 * remaining))
        expected = min(max(0., remaining - reserve), increment + remaining / 60.)
        if abs(m['turnBudget'] - expected) > 1e-8:
            raise ValueError('Wrong adaptive allowance')
        if m['decisionSeconds'] > m['turnBudget'] + .05:
            raise ValueError('Soft turn allowance exceeded by more than50ms')
        if 'adaptiveLoopSeconds' in m:
            left = m['postConstructionAvailableSeconds']
            finish = m['searchFinishReserveSeconds']
            target = m['adaptiveLoopSeconds']
            if not all(math.isfinite(x) and x >= 0 for x in (left, finish, target)):
                raise ValueError('Invalid search window')
            if abs(finish - min(.05, .1 * left)) > 1e-8 or abs(1.1 * target + finish - left) > 1e-8:
                raise ValueError('Search/settle allocation mismatch')
