"""Engine-free audit of the completed, unwired native primitive study."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]


def read(path):return json.loads(Path(path).read_text())
def digest(data):return hashlib.sha256(data).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output']
    assert plan==read(out/'protocol.json')
    for name,sha in plan['hashes'].items():assert digest((ROOT/name).read_bytes())==sha,name
    progress=read(out/'progress.json');gate=read(out/'gate.json');manifest=read(out/'manifest.json')
    assert gate['passed'] and gate['primitiveGatePassed'] and not gate['adapterWired']
    assert not gate['uciEngineValidated'] and gate['newGames']==0
    expected=['build','contracts','original','added-api-off']
    assert [x['label'] for x in progress['attempts']]==expected
    for row in progress['attempts']:
        assert row['returncode']==0 and row['status']=='completed'
        assert row['peakProcessTreeRssBytes']<6*1024**3
        execution=read(out/row['label']/'execution.json')
        assert all(row[k]==v for k,v in execution.items())
    assert read(out/'original/result.json')==read(out/'added-api-off/result.json')
    parity=read(out/'original/result.json')
    assert [c['seed'] for c in parity['cases']]==plan['seeds']
    contracts=read(out/'contracts/result.json')
    assert contracts['passed'] and len(contracts['pure'])==10
    assert contracts['native']==dict(rejectedBatches=10,atomicCommit=True,
        sharedRegretsPreserved=True,terminalValuesPreserved=True,resolvedAgain=True)
    assert manifest['changedFiles']==['src/lib.rs'] and not manifest['adapterWired']
    assert digest((ROOT/plan['parentArchive']).read_bytes())==plan['parentSha256']
    # Inspect the exact compiled-source digest against our one-method overlay.
    with ZipFile(ROOT/plan['parentArchive']) as archive:
        parent=archive.read('sources/misty/fow_rust/src/lib.rs').decode()
    assert digest(parent.encode())==plan['nativeSourceSha256']
    anchor="    /// A node's current leaf value (perspective POV). For equivalence-checking"
    assert parent.count(anchor)==1
    expected_source=parent.replace(anchor,(ROOT/'benchmarks/misty_tactical_refresh/leaf_batch.rs.inc').read_text()+anchor)
    assert manifest['hashes'][plan['build']+'/crate/src/lib.rs']==digest(expected_source.encode())
    source_pins=[x for x in manifest['hashes'] if x.startswith(plan['build']+'/crate/')]
    for path in source_pins:
        relative=path.removeprefix(plan['build']+'/crate/')
        if relative!='src/lib.rs':
            assert manifest['hashes'][path]==manifest['hashes'][plan['build']+'/parent/source/fow_rust/'+relative]
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
        sourcePinsVerified=len(plan['hashes']),compiledSourceOverlayVerified=True,
        completedProcesses=4,pureContracts=10,nativeRejectedBatches=10,
        unusedApiParityCases=2,primitiveOnly=True,adapterWired=False,uciEngineValidated=False,
        newGames=0,strengthEvidence=False,defaultChanged=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result))


if __name__=='__main__':main()
