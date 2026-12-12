"""Independent admission for the closed paired-advantage evaluation corpus.

Prepared locally while collection runs. This module is not part of the running
collector and must be qualified and pinned before a separate fitting execution.
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
from benchmarks.action_value.audit_v2 import inventory, save
from benchmarks.action_value.audit_evidence import read, sha


def independent_mapping(plan, records, prior):
    """Reconstruct families from audited sources without invoking partition.assign."""
    eligible = [r for r in records if r['eligible']]
    old = set(tuple(p) for p in prior['prefixes'])
    old_queries = set(prior['consumedEvaluationQueries'])
    by_prefix = defaultdict(list)
    by_query = defaultdict(list)
    query_by_id = {}
    for r in eligible:
        assert len(r['prefix']) == 24
        by_prefix[tuple(r['prefix'])].append(r)
        feature = r['features']
        wire = json.dumps(dict(private=feature['private'], actions=sorted(feature['actions'])),
                          sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        key = hashlib.sha256(wire).hexdigest()
        query_by_id[r['index']] = key
        by_query[key].append(r)
    excluded_query_families = set()
    for members in by_query.values():
        if len({plan['cases'][r['index']]['split'] for r in members}) > 1:
            excluded_query_families.update(tuple(r['prefix']) for r in members)
    result = {}
    for prefix, members in by_prefix.items():
        splits = {plan['cases'][r['index']]['split'] for r in members}
        reasons = set()
        if prefix in old:
            reasons.add('prior corpus family')
        if len(splits) > 1:
            reasons.add('fresh cross-split family')
        if any(query_by_id[r['index']] in old_queries for r in members):
            reasons.add('consumed private evaluation query')
        if prefix in excluded_query_families:
            reasons.add('fresh cross-split private query')
        group = 'fresh-' + str(min(r['index'] for r in members))
        for r in members:
            result[str(r['index'])] = dict(group=group,
                split='excluded' if reasons else next(iter(splits)),
                intendedSplit=plan['cases'][r['index']]['split'], exclusionReasons=sorted(reasons))
    return result


def export(plan, review_folder, output):
    records = [read(review_folder / f'parent-{i:02d}.json') for i in range(len(plan['cases']))]
    assert all(r['passed'] and r['index'] == i for i, r in enumerate(records))
    eligible = [r for r in records if r['eligible']]
    corpus = ROOT / plan['output']
    assert [r['index'] for r in eligible] == read(corpus / 'selection.json')['selected']
    catalog = read(ROOT / plan['priorCatalog'])
    assert all(sha(ROOT / p) == h for p, h in catalog['sourceHashes'].items())
    expected = independent_mapping(plan, records, catalog)
    sealed = read(corpus / 'partition.json')
    normalized = {k: dict(v, exclusionReasons=sorted(v['exclusionReasons']))
                  for k, v in sealed['mapping'].items()}
    assert normalized == expected and sealed['passed'] and not sealed['outcomesOpened']
    rows = {s: [] for s in ('validation', 'test', 'excluded')}
    decision_sources, work_counts = Counter(), Counter()
    qualified = 0
    for r in eligible:
        assert len(r['outcomes']) == 2 and all(len(a) == plan['repeats'] == 16 for a in r['outcomes'])
        assert all(y is None or y in (0., .5, 1.) for a in r['outcomes'] for y in a)
        m = expected[str(r['index'])]
        # Global metadata IDs keep original training IDs untouched. No model
        # input, outcome, family membership or source index is changed.
        rows[m['split']].append(dict(index=768 + r['index'], group=m['group'],
                                    features=r['features'], outcomes=r['outcomes']))
        decision_sources.update(r['decisionSources'])
        work_counts.update(r['workCounts'])
        qualified += r['qualified']
    assert qualified >= 6
    training = read(ROOT / plan['trainingSource'])
    assert len(training) == 454 and len({r['group'] for r in training}) == 452
    assert all(len(x) == 4 for r in training for x in r['outcomes'])
    assert sha(ROOT / plan['trainingSource']) == catalog['sourceHashes'][plan['trainingSource']]
    rows['train'] = training
    counts = {}
    for split, examples in rows.items():
        total = sum(len(x) for r in examples for x in r['outcomes'])
        censored = sum(y is None for r in examples for x in r['outcomes'] for y in x)
        groups = len({r['group'] for r in examples})
        counts[split] = dict(parents=len(examples), groups=groups, continuations=total,
                             censored=censored, censoringRate=censored / total if total else 0.)
        if split in ('validation', 'test'):
            assert groups == sealed['groups'][split] >= plan['minimumGroups'][split]
            assert len(examples) == sealed['parents'][split]
    fresh_total = sum(counts[s]['continuations'] for s in ('validation', 'test', 'excluded'))
    fresh_censored = sum(counts[s]['censored'] for s in ('validation', 'test', 'excluded'))
    collection = read(corpus / 'collection.json')
    assert fresh_total == collection['rollouts'] and fresh_censored == collection['censored']
    limit = plan['learning']['censoringLimit']
    admitted = (fresh_total > 0 and fresh_censored / fresh_total <= limit
                and all(counts[s]['censoringRate'] <= limit for s in ('train', 'validation', 'test')))
    output.mkdir(exist_ok=False)
    for split, examples in rows.items():
        save(output / f'{split}.json', examples)
    assert read(output / 'train.json') == read(ROOT / plan['trainingSource'])
    result = dict(passed=True, trainingAdmitted=admitted, counts=counts,
                  freshContinuations=fresh_total, freshCensored=fresh_censored,
                  sourceParents=len(records), eligibleParents=len(eligible),
                  trainingSource=plan['trainingSource'], trainingUnchanged=True,
                  qualifiedDecisions=qualified, decisionSources=dict(decision_sources),
                  workCounts=dict(work_counts), ineligible=[dict(index=r['index'], reason=r['reason'])
                                                        for r in records if not r['eligible']],
                  excludedFamilies={k: v for k, v in expected.items() if v['split'] == 'excluded'},
                  files={s: sha(output / f'{s}.json') for s in rows},
                  freshMetadataIndexOffset=768, wholeFamilySplits=True,
                  allCensoredPreserved=True, strengthEvidence=False, modelTrained=False)
    save(output / 'review.json', result)
    return result
