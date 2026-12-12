"""Local arithmetic/archive checks using only consumed development evidence."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.audit_case import archive,audit_checkpoint
from benchmarks.action_value.metrics import contracts as metric_contracts
from benchmarks.action_value.storage import compact

def rejected(fn):
    try:fn()
    except (AssertionError,ValueError,OSError,EOFError):return
    raise AssertionError('Corrupt archive accepted')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    a.output.mkdir(exist_ok=False)
    names=('audit_evidence','audit_case','audit_contracts','metrics','fit')
    pins={}
    for name in names:
        p=ROOT/'benchmarks/action_value'/f'{name}.py';ast.parse(p.read_text())
        pins[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
    result=dict(passed=False,sourceHashes=pins,metrics=metric_contracts())
    folder=a.output/'compression';folder.mkdir()
    (folder/'result.json').write_text(json.dumps({'records':['abcdef'*1000]*20}))
    expected=compact(folder);assert archive(folder)==expected
    packed=folder/'result.json.gz';good=packed.read_bytes()
    packed.write_bytes(good[:-1]);rejected(lambda:archive(folder));packed.write_bytes(good)
    (folder/'unexpected.json.gz').write_bytes(good);rejected(lambda:archive(folder))
    (folder/'unexpected.json.gz').unlink()
    (folder/'result.json').write_text('{}');rejected(lambda:archive(folder));(folder/'result.json').unlink()
    assert archive(folder)==expected
    result['compression']=dict(passed=True,rejectedTruncation=True,rejectedUnreceiptedFile=True,rejectedDuplicateRaw=True)
    result['developmentCheckpoints']=[]
    for index in (0,6):
        folder=ROOT/'results/sketch5-stateful-actions-2026-11-12-v1'/f'parent-{index:02d}'
        p=json.loads((folder/'parent.json').read_text())
        for k in (0,1):
            result['developmentCheckpoints'].append(dict(index=index,side=('white','black')[k],**audit_checkpoint(p,k,folder)))
    result.update(passed=True,trainedModels=0,liveCorpusOpened=False,botProcesses=0)
    with (a.output/'result.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
