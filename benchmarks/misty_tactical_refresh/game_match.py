"""Existing private-wire referee plus per-turn tactical transaction checks."""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_seed_once.match import main as parent_main


def audit_refresh(row, *, growth):
    q = row['tacticalRefresh']
    assert q['enabled'] and isinstance(q['attempted'], bool) and isinstance(q['committed'], bool)
    assert len(row['roots']) <= 32 and row['treeNodes'] <= 8192
    if growth:
        assert row['controlledGrowth'] == dict(enabled=True, expansionBudget=100,
            softSelection=True, refineAtNodeCeiling=True, defaultChanged=False)
    else:
        assert 'controlledGrowth' not in row
    if not q['attempted']:
        assert not q['committed'] and not q['queries'] and q['changedLeaves'] == 0
        return False, False
    assert q['endpoint'] == row['endpoint'] == row['ply'] and q['digest'] == row['digest']
    assert q['rootCount'] == len(row['roots']) and 0 < q['rootCount'] <= 32
    assert math.isfinite(q['seconds']) and 0 <= q['seconds'] <= .6
    assert len(q['selectedActions']) == len(set(q['selectedActions'])) <= 4
    if q['committed']:
        assert row['source'] in ('search', 'search_checkpoint')
        assert 0 < q['updatedLeaves'] == q['rootCount']*len(q['selectedActions']) <= 128
        assert 0 <= q['changedLeaves'] <= q['updatedLeaves']
        assert q['requiredIterations'] == q['oldIterations']+32
        for query in q['queries']:
            assert math.isfinite(query['value']) and -1 <= query['value'] <= 1
            if query.get('source') != 'exact king-capture override':
                assert query['completedDepth4'] and query['depth'] >= 4
        if row['iterations'] >= q['requiredIterations']:
            assert q.get('refreshedPolicyPublished') and q['resolvedIterations'] >= 32
        else:
            assert row['iterations'] == q['oldIterations']
            assert q.get('retainedPreviousPolicy') or row['completedPolicyRetained']
    else:
        assert not q.get('refreshedPolicyPublished')
    return q['committed'], bool(q.get('refreshedPolicyPublished'))


def main():
    parent_main()
    out = Path(sys.argv[sys.argv.index('--output')+1])
    plan = json.loads(Path(sys.argv[sys.argv.index('--plan')+1]).read_text())
    assert plan['candidateFeatures']['tacticalRefresh']
    paths = list(out.glob('*-metrics.jsonl'))
    candidate = next(p for p in paths if not p.name.endswith('-opponent-metrics.jsonl'))
    opponent = next(p for p in paths if p.name.endswith('-opponent-metrics.jsonl'))
    path = out/'audit.json'; audit = json.loads(path.read_text())
    try:
        rows = [json.loads(s) for s in candidate.read_text().splitlines()]
        parent = [json.loads(s) for s in opponent.read_text().splitlines()]
        assert rows and parent
        counts = [audit_refresh(r, growth=plan['candidateFeatures']['controlledGrowth']) for r in rows]
        assert all('tacticalRefresh' not in r and 'controlledGrowth' not in r for r in parent)
        audit['tacticalRefresh'] = dict(candidateDecisions=len(rows), parentDecisions=len(parent),
            attempts=sum(r['tacticalRefresh']['attempted'] for r in rows),
            committedBatches=sum(x[0] for x in counts), publishedPolicies=sum(x[1] for x in counts),
            exactConfiguration=True, allTransactionChecksPassed=True)
    except (AssertionError, KeyError, ValueError, TypeError) as error:
        audit['passed'] = False
        audit['tacticalRefresh'] = dict(allTransactionChecksPassed=False, error=repr(error))
        raise
    finally:
        path.write_text(json.dumps(audit, indent=2)+'\n')


if __name__ == '__main__': main()
