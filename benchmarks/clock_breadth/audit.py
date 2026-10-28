"""Live integrity checks and descriptive breadth/work statistics, not proxies for wins."""
import math
from modeled_belief_budget.audit import audit_live_metrics, quantile


def audit_metrics(metrics):
    for m in metrics:
        if m.get('worldTarget') != 4096:
            raise ValueError('Wrong maximum search breadth')
        # Reuse model, privacy-endpoint and hard-clock checks. The sole changed
        # configuration assertion in this new protocol is the breadth ceiling.
        adapted = dict(m, worldTarget=256)
        audit_live_metrics([adapted])
        estimate = m['constructionEstimateSeconds']
        available = m['breadthAvailableSeconds']
        target = m['clockWorldTarget']
        if not math.isfinite(estimate) or estimate < .0001 or not math.isfinite(available):
            raise ValueError('Invalid breadth controller inputs')
        if target != int(target) or not 0 <= target <= 4096:
            raise ValueError('Invalid breadth target')
        if target and (available < .05 or target != min(4096, int(max(1., .4*available/estimate)))):
            raise ValueError('Clock breadth rule mismatch')
        if not target and not m.get('fallback'):
            raise ValueError('Search result without a search attempt')


def work_summary(games):
    rows = [m for g in games for m in g['metrics']]
    attempts = [m for m in rows if m['clockWorldTarget'] > 0]
    def distribution(key, selected):
        values = [m.get(key, 0) for m in selected]
        return {'p50': quantile(values,.5), 'p95': quantile(values,.95), 'max': max(values,default=0)}
    return {'decisions':len(rows), 'searchAttempts':len(attempts),
        'fallbacks':sum(bool(m.get('fallback')) for m in rows),
        'searchDeadlineEvents':sum(any(str(x).startswith('search-deadline:') for x in m.get('resourceEvents',[])) for m in rows),
        'targetsAbove256':sum(m['clockWorldTarget']>256 for m in attempts),
        'targetsAt4096':sum(m['clockWorldTarget']==4096 for m in attempts),
        'clockWorldTarget':distribution('clockWorldTarget',attempts),
        'actualRootWorlds':distribution('rootWorlds',rows),
        'constructionSeconds':distribution('constructionSeconds',rows),
        'searchSeconds':distribution('searchSeconds',rows),
        'iterations':distribution('iterations',rows),
        'expansions':distribution('expansions',rows),
        'modelWorkSeconds':distribution('modelWorkSeconds',rows)}
