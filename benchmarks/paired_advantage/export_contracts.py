"""Exercise complete export admission on synthetic, isolated files only.

Run under compute_slot.py. This does not change the registered collection,
learning objective or any game record, and never opens fresh game outcomes.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paired_advantage import audit
from benchmarks.paired_advantage.partition import assign, query_key
from benchmarks.action_value.audit_evidence import sha


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        json.dump(value, f, allow_nan=False)


def fixture(root, variant):
    plan = dict(output='corpus', priorCatalog='prior.json', trainingSource='train.json',
                repeats=16, minimumGroups=dict(validation=96, test=96),
                learning=dict(censoringLimit=.02),
                cases=[dict(split='validation' if i < 128 else 'test') for i in range(256)])
    train = [dict(index=i, group=i % 452, features=dict(synthetic=i),
                  outcomes=[[0., .5, 1., .5], [1., .5, 0., .5]]) for i in range(454)]
    save(root / 'train.json', train)
    records, sources = [], []
    for i in range(256):
        eligible = i % 128 < 104
        row = dict(index=i, passed=True, eligible=eligible, reason='synthetic ineligible')
        if eligible:
            local = i % 128
            prefix = 'old' if local == 0 else 'cross' if local == 1 else str(i)
            query = 'duplicate' if local == 2 else 'consumed' if local == 3 else str(i)
            features = dict(private=dict(syntheticQuery=query), actions=['a1a2', 'b2b3'])
            outcomes = [[0., .5, 1., .5] * 4, [1., .5, 0., .5] * 4]
            if i == 4:
                outcomes[0][-1] = None
            if variant == 'over-censor-limit' and i in (5, 6, 7):
                outcomes = [[None] * 16, [None] * 16]
            if variant == 'short-repeat' and i == 5:
                outcomes[0].pop()
            row.update(prefix=[prefix] * 24, features=features, outcomes=outcomes,
                       qualified=1, decisionSources=dict(search=10), workCounts={'128': 10})
            sources.append(dict(index=i, split=plan['cases'][i]['split'],
                                prefix=row['prefix'], query=query_key(features)))
        records.append(row)
    prior = dict(prefixes=[['old'] * 24], consumedEvaluationQueries=[sources[3]['query']],
                 sourceHashes={'train.json': sha(root / 'train.json')})
    mapping = assign(sources, prior)
    counts = {s: sum(m['split'] == s for m in mapping.values())
              for s in ('validation', 'test', 'excluded')}
    groups = {s: len({m['group'] for m in mapping.values() if m['split'] == s}) for s in counts}
    assert counts == dict(validation=100, test=100, excluded=8)
    assert groups == dict(validation=100, test=100, excluded=6)
    sealed = dict(mapping=mapping, groups=groups, parents=counts, passed=True, outcomesOpened=False)
    if variant == 'opened-outcomes':
        sealed['outcomesOpened'] = True
    if variant == 'wrong-partition':
        sealed['mapping'] = deepcopy(mapping)
        sealed['mapping']['4']['split'] = 'test'
    if variant == 'changed-training':
        prior['sourceHashes']['train.json'] = '0' * 64
    selected = [r['index'] for r in records if r['eligible']]
    total = sum(len(a) for r in records if r['eligible'] for a in r['outcomes'])
    censored = sum(y is None for r in records if r['eligible'] for a in r['outcomes'] for y in a)
    if variant == 'wrong-total':
        total += 1
    save(root / 'prior.json', prior)
    save(root / 'corpus/selection.json', dict(selected=selected))
    save(root / 'corpus/partition.json', sealed)
    save(root / 'corpus/collection.json', dict(rollouts=total, censored=censored))
    for r in records:
        save(root / f'reviews/parent-{r["index"]:02d}.json', r)
    return plan, records, train


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    out = args.output.resolve()
    assert out.is_relative_to(ROOT / 'results')
    out.mkdir(exist_ok=False)
    paths = ['benchmarks/paired_advantage/' + name for name in
             ('export_contracts.py', 'audit.py', 'partition.py')]
    pins = {p: sha(ROOT / p) for p in paths}

    def guard(event, values):
        if event != 'open' or not isinstance(values[0], (str, bytes, os.PathLike)):
            return
        path = Path(os.fsdecode(values[0])).resolve()
        assert not any(s in str(path) for s in ('sketch5-paired-advantage-corpus-',
                                               'sketch5-action-value-corpus-')), 'Fresh outcome access'
    sys.addaudithook(guard)
    results = []
    previous_root = audit.ROOT
    try:
        for variant in ('clean', 'over-censor-limit', 'short-repeat', 'opened-outcomes',
                        'wrong-partition', 'changed-training', 'wrong-total'):
            root = out / variant
            root.mkdir()
            plan, records, train = fixture(root, variant)
            audit.ROOT = root
            try:
                review = audit.export(plan, root / 'reviews', root / 'export')
            except AssertionError:
                assert variant not in ('clean', 'over-censor-limit'), variant
                results.append(dict(variant=variant, rejected=True))
                continue
            assert variant in ('clean', 'over-censor-limit'), variant
            assert review['trainingAdmitted'] == (variant == 'clean')
            assert review['trainingUnchanged'] and review['eligibleParents'] == 208
            assert len(review['ineligible']) == 48 and len(review['excludedFamilies']) == 8
            actual = {s: audit.read(root / f'export/{s}.json')
                      for s in ('train', 'validation', 'test', 'excluded')}
            assert actual['train'] == train
            exported = actual['validation'] + actual['test'] + actual['excluded']
            for row in exported:
                source = records[row['index'] - 768]
                assert row['features'] == source['features'] and row['outcomes'] == source['outcomes']
            assert {r['index'] for r in actual['train']}.isdisjoint(r['index'] for r in exported)
            assert sum(y is None for r in exported for a in r['outcomes'] for y in a) == review['freshCensored']
            assert review['counts']['validation']['groups'] == review['counts']['test']['groups'] == 100
            results.append(dict(variant=variant, admitted=review['trainingAdmitted'],
                                preservedAllOutcomes=True, metadataDisjoint=True))
    finally:
        audit.ROOT = previous_root
    assert all(sha(ROOT / p) == h for p, h in pins.items())
    result = dict(passed=True, syntheticOnly=True, freshCorpusOpened=False,
                  variants=results, inputHashes=pins, realDataFits=False, strengthEvidence=False)
    save(out / 'result.json', result)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
