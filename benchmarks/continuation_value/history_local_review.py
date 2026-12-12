"""Passive re-audit of fetched artifacts, mapping remote paths to this checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    from benchmarks.continuation_value import history_review as reviewer
    remote=Path('/mnt/md0/jcliu/fog-of-war')
    def local(path):
        path=Path(path)
        if path.is_relative_to(remote):return ROOT/path.relative_to(remote)
        assert path.resolve().is_relative_to(ROOT)
        return path
    reviewer.read=lambda p:json.loads(local(p).read_text())
    reviewer.sha=lambda p:hashlib.sha256(local(p).read_bytes()).hexdigest()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];manifest=reviewer.read(out/'manifest.json')
    assert reviewer.read(out/'inputs-before.json')==reviewer.read(out/'inputs-after.json')==manifest['hashes']
    assert reviewer.read(out/'protocol.json')==plan and reviewer.sha(a.plan)==manifest['protocolSha256']
    for path,digest in plan['hashes'].items():assert reviewer.sha(ROOT/path)==digest
    assert reviewer.read(out/'terminal.json')['failed'] is False
    data=reviewer.data_review(plan,remote/plan['output'])
    predictions=reviewer.prediction_review(plan,remote/plan['output'])
    assert data==reviewer.read(out/'data-review.json') and predictions==reviewer.read(out/'prediction-review.json')
    hardware=reviewer.read(out/'hardware.json');lanes=hardware['lanes']
    assert len({c for lane in lanes for c in lane})==sum(map(len,lanes))
    runs=reviewer.read(out/'training-executions.json');assert len(runs)==6
    for r in runs:
        assert r['ok'] and r['returncode']==0 and not r['timedOut'] and r['cpus'] in lanes
    result=dict(passed=True,localPins=len(plan['hashes']),remotePins=len(manifest['hashes']),
                data=data,predictions=predictions,parallelLanes=len(lanes),
                sourceSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),strengthEvidence=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result))


if __name__=='__main__':main()
