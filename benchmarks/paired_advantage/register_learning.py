"""Register fitting only after the existing fresh evaluation corpus closes."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.action_value.register_learning_v2 import closure, read, sha


def validate(corpus, plan_path, receipt):
    assert corpus['id'] == 'sketch5-paired-advantage-corpus-2026-11-12-v1'
    assert receipt['id'] == corpus['id'] and receipt['processPresent'] is False
    assert receipt['stateStatus'] == receipt['progressStatus'] == 'completed'
    assert receipt['sourceAndComputeReadLocksHeld'] is True
    assert not receipt['terminal']['failed'] and receipt['terminal']['provenancePassed']
    assert receipt['protocolSha256'] == sha(plan_path)
    assert receipt['inputHashesBefore'] == receipt['inputHashesAfter'] == receipt['inputHashes']
    for p, h in {**corpus['hashes'], **corpus['remoteHashes']}.items():
        assert receipt['inputHashes'][p] == h, p
    prefix = corpus['output'] + '/'
    assert receipt['files'] and all(p.startswith(prefix) and '..' not in Path(p).parts for p in receipt['files'])
    for name in ('protocol.json', 'manifest.json', 'inputs-before.json', 'inputs-after.json',
                 'progress.json', 'terminal.json', 'selection.json', 'partition.json',
                 'continuation-tasks.json', 'collection.json'):
        assert prefix + name in receipt['files']
    assert receipt['files'][prefix + 'protocol.json'] == sha(plan_path)
    for digest in [*receipt['files'].values(), *receipt['inputHashes'].values()]:
        assert len(digest) == 64 and set(digest) <= set('0123456789abcdef')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus-plan', type=Path, required=True)
    ap.add_argument('--receipt', type=Path, required=True)
    a = ap.parse_args()
    plan_path, receipt_path = a.corpus_plan.resolve(), a.receipt.resolve()
    assert plan_path.is_relative_to(ROOT / 'benchmarks/plans') and receipt_path.is_relative_to(ROOT / 'results')
    corpus, receipt = read(plan_path), read(receipt_path)
    validate(corpus, plan_path, receipt)
    identity = 'sketch5-paired-advantage-learning-2026-11-12-v1'
    fixture = 'results/local-paired-fitting-2026-11-12-v1'
    check = read(ROOT / fixture / 'result.json')
    assert check['passed'] and check['syntheticOnly'] and not check['freshCorpusOpened']
    assert read(ROOT / fixture / 'prediction-review.json')['passed']
    audit_contracts = 'results/paired-advantage-admission-contracts-2026-11-12-v1.json'
    assert read(ROOT / audit_contracts)['passed']
    environment = 'results/sketch5-public-policy-model-2026-11-12-v1/environment.json'
    paths = closure({str(plan_path.relative_to(ROOT)), str(receipt_path.relative_to(ROOT)),
        'docs/paired-advantage-fitting-2026-11-12.md', audit_contracts,
        fixture + '/result.json', fixture + '/prediction-review.json', fixture + '/inputs-before.json',
        'benchmarks/paired_advantage/register_learning.py', 'benchmarks/paired_advantage/learning_study.py',
        'benchmarks/paired_advantage/audit.py', 'benchmarks/paired_advantage/audit_case.py',
        'benchmarks/paired_advantage/fit.py', 'benchmarks/paired_advantage/learning_review.py',
        'benchmarks/paired_advantage/learning_contracts.py',
        'scripts/remote_paired_advantage_freeze.py', 'scripts/remote_paired_advantage_learning.py',
        'scripts/remote_paired_advantage_learning_status.py', 'scripts/learning/paired_advantage_learning_worker.py',
        'scripts/learning/process_tree.py', 'scripts/remote_worker.py'})
    paths = closure(paths | set(read(ROOT / audit_contracts)['inputHashes']))
    local = {p: sha(ROOT / p) for p in sorted(paths)}
    assert all(sha(ROOT / p) == h for p, h in read(ROOT / fixture / 'inputs-before.json').items())
    assert all(sha(ROOT / p) == h for p, h in read(ROOT / audit_contracts)['inputHashes'].items())
    remote = {**receipt['inputHashes'], **receipt['files'], environment: sha(ROOT / environment)}
    for p, h in local.items():
        if p in remote:
            assert remote.pop(p) == h, ('Changed frozen dependency', p)
    plan = dict(id=identity, status='registered', registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/paired_advantage/learning_study.py', output='results/' + identity,
        protocol='docs/paired-advantage-fitting-2026-11-12.md', corpusPlan=str(plan_path.relative_to(ROOT)),
        corpusPlanSha256=sha(plan_path), corpusReceipt=str(receipt_path.relative_to(ROOT)),
        python=corpus['learningPython'], auditInterpreter=corpus['python'],
        environmentReceipt=environment, resourceProfile='learning-rss-v1',
        resources=deepcopy(corpus['resources']), wallSeconds=14400, learning=deepcopy(corpus['learning']),
        hashes=local, remoteHashes=remote, syntheticQualification=fixture + '/result.json',
        realFitsRequireCompleteIndependentAudit=True, strengthEvidence=False,
        automaticGames=False, defaultChanged=False)
    destination = ROOT / 'benchmarks/plans' / (identity + '.json')
    with destination.open('x') as f:
        json.dump(plan, f, indent=2, allow_nan=False)
        f.write('\n')
    print(json.dumps(dict(plan=str(destination.relative_to(ROOT)), sourcePins=len(local),
                          remotePins=len(remote), fits=4)))


if __name__ == '__main__':
    main()
