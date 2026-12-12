"""Reject invalid abstraction/search accounting without hiding failed games."""
import math


def audit_metrics(rows):
    result = dict(decisions=0, normal=0, abstractSearch=0, knowledgeOnly=0,
                  evaluatedOrdinary=0, evaluatedStress=0, interrupted=0)
    last = -1
    for row in rows:
        mode = row.get('compactMode')
        if mode not in ('normal-search', 'abstract-search', 'knowledge-only'):
            raise ValueError('Missing compact decision mode')
        if (mode == 'normal-search') == bool(row.get('fallback')):
            raise ValueError('Compact backup escaped fallback-only scope')
        if row.get('compactPlies', -1) < last:
            raise ValueError('Private tracker moved backwards')
        last = row['compactPlies']
        if row['decisionSeconds'] > row['turnBudget'] + .35:
            raise ValueError('Total turn allowance exceeded')
        result['decisions'] += 1
        if mode == 'normal-search':
            result['normal'] += 1
            continue
        if row.get('compactMainBeliefModified') is not False or row.get('compactHistoricalValidityClaim') is not False:
            raise ValueError('Approximate scenarios misrepresented as exact belief')
        for name in ('compactSeconds', 'compactBudget'):
            if not math.isfinite(row.get(name, -1)) or row[name] < 0:
                raise ValueError('Invalid compact time')
        if row['compactBudget'] > 1.001 or row['compactSeconds'] > row['compactBudget'] + .15:
            raise ValueError('Compact deadline exceeded')
        if row['compactSafeActions'] and not row['compactChosenSafe']:
            raise ValueError('Missed a certified immediate escape')
        n = row['compactEvaluatedOrdinary']
        if (mode == 'abstract-search') != (n > 0):
            raise ValueError('Incomplete or stale policy published')
        if not (0 <= n <= row['compactOrdinary'] <= 64 and
                0 <= row['compactEvaluatedStress'] <= row['compactStress'] <= 16):
            raise ValueError('Unbalanced scenario accounting')
        result['abstractSearch' if n else 'knowledgeOnly'] += 1
        result['evaluatedOrdinary'] += n
        result['evaluatedStress'] += row['compactEvaluatedStress']
        result['interrupted'] += bool(row['compactInterrupted'])
    return result


def eligible(report):
    return (report.get('complete') is True and report.get('cases') == 16 and
            report.get('errors') == [] and report.get('solveDecisions', 0) > 0 and
            report.get('evaluatedDecisions', 0) >= .5*report['solveDecisions'] and
            report.get('authenticEvaluated', 0) >= 1)
