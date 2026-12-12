"""Synthetic closed-receipt and independent family-exclusion controls."""
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paired_advantage.audit import independent_mapping
from benchmarks.paired_advantage.partition import assign, query_key
from benchmarks.paired_advantage.register_learning import validate, sha


def main():
    out = ROOT / 'results/paired-advantage-admission-fixture-2026-11-12-v1'
    out.mkdir(exist_ok=False)
    names = ['benchmarks/paired_advantage/' + name for name in
             ('admission_contracts.py', 'audit.py', 'partition.py', 'register_learning.py')]
    pins = {p: sha(ROOT / p) for p in names}
    plan = dict(id='sketch5-paired-advantage-corpus-2026-11-12-v1', output='results/fixture',
                hashes={'synthetic-source.py': 'a' * 64}, remoteHashes={})
    path = out / 'plan.json'
    path.write_text(json.dumps(plan))
    files = {plan['output'] + '/' + name: 'b' * 64 for name in
             ('protocol.json', 'manifest.json', 'inputs-before.json', 'inputs-after.json',
              'progress.json', 'terminal.json', 'selection.json', 'partition.json',
              'continuation-tasks.json', 'collection.json')}
    files[plan['output'] + '/protocol.json'] = sha(path)
    receipt = dict(id=plan['id'], processPresent=False, stateStatus='completed',
                   progressStatus='completed', sourceAndComputeReadLocksHeld=True,
                   terminal=dict(failed=False, provenancePassed=True), protocolSha256=sha(path),
                   inputHashes=dict(plan['hashes']), inputHashesBefore=dict(plan['hashes']),
                   inputHashesAfter=dict(plan['hashes']), files=files)
    validate(plan, path, receipt)
    variants = []
    for key, value in [('processPresent', True), ('stateStatus', 'running'),
                       ('sourceAndComputeReadLocksHeld', False), ('protocolSha256', 'c' * 64),
                       ('id', 'another-study')]:
        bad = deepcopy(receipt)
        bad[key] = value
        variants.append((key, bad))
    bad = deepcopy(receipt); bad['terminal']['failed'] = True; variants.append(('failed', bad))
    bad = deepcopy(receipt); bad['inputHashesAfter']['synthetic-source.py'] = 'c' * 64; variants.append(('changed-input', bad))
    bad = deepcopy(receipt); del bad['files']['results/fixture/collection.json']; variants.append(('partial', bad))
    bad = deepcopy(receipt); bad['files']['results/fixture/../escape.json'] = 'b' * 64; variants.append(('outside-output', bad))
    bad = deepcopy(receipt); bad['files']['results/fixture/collection.json'] = 'bad'; variants.append(('invalid-digest', bad))
    rejected = []
    for label, bad in variants:
        try:
            validate(plan, path, bad)
        except AssertionError:
            rejected.append(label)
        else:
            raise AssertionError('Invalid closed receipt admitted: ' + label)
    fixture = [(0, 'validation', 'a', 'private-a'), (1, 'test', 'a', 'private-b'),
               (2, 'test', 'old', 'private-c'), (3, 'validation', 'c', 'used'),
               (4, 'validation', 'd', 'private-d'), (5, 'validation', 'd', 'private-e'),
               (6, 'test', 'f', 'private-f'), (7, 'validation', 'x', 'cross'),
               (8, 'test', 'y', 'cross')]
    cases = [dict(split=s) for i, s, p, q in fixture]
    records, source_rows = [], []
    for i, split, prefix, query in fixture:
        features = dict(private=dict(view=query), actions=['a1a2', 'b2b3'])
        records.append(dict(index=i, eligible=True, prefix=[prefix] * 24, features=features))
        source_rows.append(dict(index=i, split=split, prefix=[prefix] * 24, query=query_key(features)))
    prior = dict(prefixes=[['old'] * 24], consumedEvaluationQueries=[source_rows[3]['query']])
    expected = independent_mapping(dict(cases=cases), records, prior)
    sealed = assign(source_rows, prior)
    normalized = {k: dict(v, exclusionReasons=sorted(v['exclusionReasons'])) for k, v in sealed.items()}
    assert expected == normalized
    assert {int(k) for k, v in expected.items() if v['split'] != 'excluded'} == {4, 5, 6}
    assert expected['4']['group'] == expected['5']['group']
    assert all(sha(ROOT / p) == h for p, h in pins.items())
    result = dict(passed=True, syntheticOnly=True, noFreshCorpusOpened=True,
                  acceptedClosedReceipt=True, rejectedReceipts=rejected,
                  independentlyCheckedFamilies=len(expected), retainedSyntheticParents=[4, 5, 6],
                  inputHashes=pins, realDataFits=False, strengthEvidence=False)
    target = ROOT / 'results/paired-advantage-admission-contracts-2026-11-12-v1.json'
    with target.open('x') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
