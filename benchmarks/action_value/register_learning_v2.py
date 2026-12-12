"""Register the fixed fitting execution from a closed remote corpus inventory.

The receipt must come from a verified exited supervisor and include raw hashes
of every closed corpus file. This helper is passive and does not launch anything.
"""
import argparse
import ast
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def closure(initial):
    paths=set(initial);pending=list(paths);seen=set()
    while pending:
        name=pending.pop()
        if name in seen:continue
        seen.add(name);path=ROOT/name
        if path.suffix!='.py':continue
        for node in ast.walk(ast.parse(path.read_text())):
            modules=[]
            if isinstance(node,ast.Import):modules=[v.name for v in node.names]
            elif isinstance(node,ast.ImportFrom) and node.module:
                modules=[node.module,*[node.module+'.'+v.name for v in node.names]]
            for module in modules:
                relative=Path(*module.split('.')).with_suffix('.py')
                for base in (ROOT,ROOT/'benchmarks',ROOT/'vendor/mit-starter'):
                    candidate=base/relative
                    if candidate.is_file():
                        dependency=str(candidate.relative_to(ROOT));paths.add(dependency)
                        if dependency not in seen:pending.append(dependency)
                        break
    return paths


def validate(corpus,corpus_path,receipt):
    assert corpus['id']=='sketch5-action-value-corpus-2026-11-12-v2'
    assert receipt['id']==corpus['id'] and receipt['processPresent'] is False
    assert receipt['stateStatus']=='completed' and receipt['progressStatus']=='completed'
    assert receipt['sourceAndComputeReadLocksHeld']is True
    assert receipt['terminal']['failed'] is False and receipt['terminal']['provenancePassed']
    assert receipt['protocolSha256']==sha(corpus_path)
    assert receipt['inputHashesBefore']==receipt['inputHashesAfter']==receipt['inputHashes']
    for name,digest in {**corpus['hashes'],**corpus['remoteHashes']}.items():
        assert receipt['inputHashes'][name]==digest,name
    prefix=corpus['output']+'/'
    files=receipt['files'];assert files and all(p.startswith(prefix) and '..'not in Path(p).parts for p in files)
    for name in ('protocol.json','manifest.json','inputs-before.json','inputs-after.json',
                 'progress.json','terminal.json','selection.json','partition.json',
                 'continuation-tasks.json','collection.json'):
        assert prefix+name in files,name
    assert files[prefix+'protocol.json']==sha(corpus_path)
    for digest in [*files.values(),*receipt['inputHashes'].values()]:
        assert len(digest)==64 and set(digest)<=set('0123456789abcdef')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--corpus-plan',type=Path,required=True)
    ap.add_argument('--receipt',type=Path,required=True);args=ap.parse_args()
    corpus_path=args.corpus_plan.resolve();receipt_path=args.receipt.resolve()
    assert corpus_path.is_relative_to(ROOT/'benchmarks/plans') and receipt_path.is_relative_to(ROOT/'results')
    corpus=read(corpus_path);receipt=read(receipt_path);validate(corpus,corpus_path,receipt)
    identity='sketch5-action-value-learning-2026-11-12-v2'
    prior='results/sketch5-action-value-learning-2026-11-12-v1'
    previous=read(ROOT/prior/'terminal.json')
    assert previous['failed'] and previous['provenancePassed'] and not previous['modelTrained'] and not previous['trainingAdmitted']
    assert not list((ROOT/prior).glob('calibration-*')) and not list((ROOT/prior).glob('representation-*'))
    diagnosis='results/action-value-feature-differences-2026-11-12-v3.json'
    evidence=read(ROOT/diagnosis);assert evidence['passed'] and not evidence['outcomesOpened']
    assert all(not r['producerDifferences'] for r in evidence['rows'])
    assert all(d['path'] in ('/search/0/5','/search/1/5') and abs(d['delta'])<=2e-16 for r in evidence['rows'] for d in r['learnerDifferences'])
    destination=ROOT/'benchmarks/plans'/f'{identity}.json';assert not destination.exists()
    fixture='results/local-action-value-fitting-2026-11-12-v1'
    assert read(ROOT/fixture/'result.json')['passed'] and read(ROOT/fixture/'prediction-review.json')['passed']
    environment='results/sketch5-public-policy-model-2026-11-12-v1/environment.json'
    paths=closure({
        str(corpus_path.relative_to(ROOT)),str(receipt_path.relative_to(ROOT)),
        'docs/action-value-learning-2026-11-12.md','docs/action-value-fitting-preflight-2026-11-12.md',
        'docs/action-value-audit-interpreter-repair-2026-11-12.md',diagnosis,
        'scripts/remote_action_value_feature_diagnostic.py',
        fixture+'/result.json',fixture+'/prediction-review.json',
        'benchmarks/action_value/register_learning_v2.py','benchmarks/action_value/learning_study_v3.py',
        'benchmarks/action_value/audit_case_v2.py','benchmarks/action_value/fit.py',
        'benchmarks/action_value/learning_contracts.py','benchmarks/action_value/learning_review.py',
        'scripts/remote_action_value_learning_v2.py','scripts/remote_action_value_learning_status_v2.py',
        'scripts/remote_action_value_freeze.py',
        'scripts/learning/action_value_learning_worker_v2.py','scripts/learning/process_tree.py',
        'scripts/remote_worker.py'})
    local={p:sha(ROOT/p) for p in sorted(paths)}
    remote={**receipt['inputHashes'],**receipt['files'],environment:sha(ROOT/environment)}
    for name in ('terminal.json','failure.json','progress.json','inputs-before.json','inputs-after.json','inventory-review.json','synthetic-contracts/result.json'):
        path=prior+'/'+name;remote[path]=sha(ROOT/path)
    for name,digest in local.items():
        if name in remote:assert remote.pop(name)==digest,('Changed frozen dependency',name)
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/action_value/learning_study_v3.py',output='results/'+identity,
        protocol='docs/action-value-audit-interpreter-repair-2026-11-12.md',corpusPlan=str(corpus_path.relative_to(ROOT)),
        corpusPlanSha256=sha(corpus_path),corpusReceipt=str(receipt_path.relative_to(ROOT)),
        python=corpus['learningPython'],environmentReceipt=environment,resourceProfile='learning-rss-v1',
        resources=deepcopy(corpus['resources']),wallSeconds=14400,learning=deepcopy(corpus['learning']),
        hashes=local,remoteHashes=remote,syntheticQualification=fixture+'/result.json',
        realFitsRequireCompleteIndependentAudit=True,strengthEvidence=False,
        automaticGames=False,defaultChanged=False,priorFailedExecution=prior,
        auditInterpreter=corpus['python'],strictFeatureEqualityUnchanged=True,
        noPriorRealDataFits=True,noGamesRerun=True)
    with destination.open('x')as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(destination.relative_to(ROOT)),sourcePins=len(local),
        remotePins=len(remote),fits=4,registeredLearningSpecificationUnchanged=True)))


if __name__=='__main__':main()
