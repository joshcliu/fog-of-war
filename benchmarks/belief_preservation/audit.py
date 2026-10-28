"""Fail closed on stale search inputs, lost-support claims, and clock overspend."""
import math


def audit_metrics(rows, mode):
    counts = dict(decisions=0, fallbacks=0, published=0, incomplete=0, capacityStalls=0,
                  archivedEmissions=0, maxStored=0, maxBeliefSeconds=0)
    previous = dict(preservationOperations=0, preservationGenerated=0,
                    preservationYields=0, preservationArchivedEmissions=0)
    for row in rows:
        if row.get('preservationMode') != mode or row.get('reductions') != 0:
            raise ValueError('Wrong mechanism or lossy reduction in independent candidate')
        if row.get('preservationProvenEmpty'):
            raise ValueError('Exact represented support contradicts a real private history')
        for key in previous:
            value = row.get(key)
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value < previous[key]:
                raise ValueError('Invalid/nonmonotone tracking metric: ' + key)
            previous[key] = value
        published = row.get('preservationPublished') is True
        if not row.get('fallback') and not published:
            raise ValueError('Search used an unpublished/stale support set')
        if published and (row.get('depleted') or row.get('positions', 0) <= 0):
            raise ValueError('Current support and controller disagree')
        if mode == 'exact' and published and not row.get('preservationComplete'):
            raise ValueError('Exact arm published before exhaustive completion')
        if mode == 'backlog' and published and row.get('positions', 0) > 1000:
            raise ValueError('Active backlog threshold exceeded')
        elapsed = row.get('preservationSeconds', -1)
        if not math.isfinite(elapsed) or elapsed < 0 or elapsed > .35 * row['turnBudget'] + .15:
            raise ValueError('Belief allowance exceeded tolerance')
        if row['decisionSeconds'] > row['turnBudget'] + .35:
            raise ValueError('Total turn allowance exceeded tolerance')
        counts['decisions'] += 1
        counts['fallbacks'] += bool(row.get('fallback'))
        counts['published'] += published
        counts['incomplete'] += not row.get('preservationComplete', False)
        counts['capacityStalls'] += bool(row.get('preservationCapacityBlocked'))
        counts['maxStored'] = max(counts['maxStored'], row['preservationStored'])
        counts['maxBeliefSeconds'] = max(counts['maxBeliefSeconds'], elapsed)
    counts['archivedEmissions'] = previous['preservationArchivedEmissions']
    return counts


def eligible(summary):
    return bool(summary.get('complete') and summary.get('cases') == 12 and
                summary.get('published', 0) >= .75 * summary.get('decisions', 1) and
                summary.get('decisions', 0) > 0 and summary.get('errors') == [] and
                summary.get('capacityStalls') == 0)
