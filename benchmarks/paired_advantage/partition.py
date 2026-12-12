"""Outcome-blind exclusion of reused families and private evaluation queries."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from benchmarks.action_value.storage import read

ROOT = Path(__file__).resolve().parents[2]


def query_key(features):
    # Changing sampled search numbers must not bypass private-context deduplication.
    value = dict(private=features['private'], actions=sorted(features['actions']))
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def assign(rows, prior):
    old_prefixes = {tuple(p) for p in prior['prefixes']}
    old_queries = set(prior['consumedEvaluationQueries'])
    buckets = defaultdict(list)
    for r in rows:
        assert r['split'] in ('validation', 'test') and len(r['prefix']) == 24
        buckets[tuple(r['prefix'])].append(r)
    mapping = {}
    for prefix, members in buckets.items():
        reasons = []
        if prefix in old_prefixes:
            reasons.append('prior corpus family')
        splits = {r['split'] for r in members}
        if len(splits) > 1:
            reasons.append('fresh cross-split family')
        if any(r['query'] in old_queries for r in members):
            reasons.append('consumed private evaluation query')
        split = 'excluded' if reasons else next(iter(splits))
        group = 'fresh-' + str(min(r['index'] for r in members))
        for r in members:
            mapping[str(r['index'])] = dict(group=group, split=split,
                                           intendedSplit=r['split'], exclusionReasons=reasons)
    # Also group context collisions across differing prefixes conservatively:
    # exclude entire families on both sides instead of splitting duplicate queries.
    queries = defaultdict(list)
    for r in rows:
        queries[r['query']].append(r)
    for members in queries.values():
        if len({r['split'] for r in members}) <= 1:
            continue
        affected = {mapping[str(r['index'])]['group'] for r in members}
        for m in mapping.values():
            if m['group'] in affected:
                m['split'] = 'excluded'
                m['exclusionReasons'] = sorted(set(m['exclusionReasons'] + ['fresh cross-split private query']))
    return mapping


def partition(plan, out, results):
    prior = read(ROOT / plan['priorCatalog'])
    rows = []
    for i, result in enumerate(results):
        if not result['eligible']:
            continue
        parent = read(out / f'parent-{i:02d}/parent.json')
        features = read(out / f'parent-{i:02d}/features.json')
        rows.append(dict(index=i, split=plan['cases'][i]['split'],
                         prefix=[f['move'] for f in parent['frames'][1:25]],
                         query=query_key(features)))
    mapping = assign(rows, prior)
    groups = {s: len({r['group'] for r in mapping.values() if r['split'] == s})
              for s in ('validation', 'test', 'excluded')}
    counts = Counter(r['split'] for r in mapping.values())
    return dict(passed=all(groups[s] >= n for s, n in plan['minimumGroups'].items()),
                mapping=mapping, groups=groups, parents=dict(counts), inputs=rows,
                priorCatalog=plan['priorCatalog'], outcomesOpened=False)


def contracts():
    def row(i, split, prefix, query):
        return dict(index=i, split=split, prefix=[prefix] * 24, query=query)
    rows = [row(0, 'validation', 'a', 'a'), row(1, 'test', 'a', 'b'),
            row(2, 'test', 'old', 'c'), row(3, 'validation', 'c', 'used'),
            row(4, 'validation', 'd', 'd'), row(5, 'validation', 'd', 'e'),
            row(6, 'test', 'f', 'f'), row(7, 'validation', 'x', 'same'),
            row(8, 'test', 'y', 'same')]
    m = assign(rows, dict(prefixes=[['old'] * 24], consumedEvaluationQueries=['used']))
    assert all(m[str(i)]['split'] == 'excluded' for i in (0, 1, 2, 3, 7, 8))
    assert m['4']['group'] == m['5']['group'] and m['4']['split'] == 'validation'
    assert m['6']['split'] == 'test'
    f = dict(private=dict(view='?' * 64), actions=['b2b3', 'a2a3'], search=[[1], [2]])
    assert query_key(f) == query_key(dict(f, actions=f['actions'][::-1], search=[[9], [8]]))
    return dict(passed=True, oldFamilyExcluded=True, consumedQueryExcluded=True,
                freshCrossSplitExcluded=True, wholeFamilies=True, outcomeFieldsRead=False)
