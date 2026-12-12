"""Terminal audit of parent-owned telemetry qualification, not a corpus."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output']
    terminal=json.loads((out/'terminal.json').read_text())
    assert not terminal['failed'] and terminal['provenancePassed']
    assert len(plan['qualification'])==8 and len(plan['smoke'])==24 and not plan['parents']
    progress=json.loads((out/'progress.json').read_text())
    assert progress['status']=='completed' and len(progress['attempts'])==32
    assert all(x['ok'] for x in progress['attempts'])
    contract=json.loads((out/'ipc-contracts.json').read_text());assert contract['passed'] and len(contract['checks'])==9
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in contract['hashes'].items())
    component=a.output.with_suffix('.component.json')
    subprocess.run([sys.executable,'-B',str(ROOT/'benchmarks/belief_value/review.py'),
        '--plan',str(a.plan),'--output',str(component),'--partial'],cwd=ROOT,check=True)
    checked=json.loads(component.read_text())
    assert checked['passed'] and checked['parentGames']==0 and checked['smokeGames']==24
    assert len(checked['closedQualifications'])==8 and not checked['failures']
    assert checked['maxLoggingSeconds']<=.05
    for folder in out.glob('smoke-*'):
        if not folder.is_dir():continue
        for path in folder.glob('*-metrics.jsonl'):
            for line in path.read_text().splitlines():
                row=json.loads(line);log=row.get('beliefLogging')
                if log:
                    assert log['storage']=='parent-owned-unix-socket' and log['transportBytes']<=16*1024*1024
                    assert 0<=log['cpuSeconds']<=log['seconds']+.005
    for folder in out.glob('smoke-*'):
        if not folder.is_dir():continue
        drains=json.loads((folder/'ipc-drains.json').read_text())
        for side,drain in drains.items():
            path=folder/(side+'-belief.jsonl');lines=path.read_bytes().splitlines(keepends=True)
            rows=[json.loads(t)for t in(folder/(side+'-metrics.jsonl')).read_text().splitlines()]
            assert drain['complete'] and drain['records']==len(lines)==len(rows)
            assert drain['bytes']==path.stat().st_size
            total=0
            for line,row in zip(lines,rows):
                total+=len(line);assert row['beliefLogging']['transportBytes']==total
    for folder in out.glob('qualification-*/on'):
        drain=json.loads((folder/'ipc-drain.json').read_text())
        assert drain['complete'] and drain['records']==1 and drain['bytes']==(folder/'belief.jsonl').stat().st_size
    report=dict(passed=True,study=plan['id'],completed=True,fixedWorkParityCases=8,
        shortGames=24,loggedDecisions=checked['privateTurns'],maxLoggingSeconds=checked['maxLoggingSeconds'],
        localPins=checked['localPins'],remotePins=checked['remotePins'],
        parentOwnedStorageAndForcedKillContractsPassed=True,rulesPrivateViewsClocksAndProvenancePassed=True,
        component=str(component),componentSha256=hashlib.sha256(component.read_bytes()).hexdigest(),
        protocolSha256=hashlib.sha256(a.plan.read_bytes()).hexdigest(),
        modelTrained=False,strengthEvidence=False,automaticCorpus=False,
        reviewerSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        reviewerRepair='Exclude smoke-completed.json from directory iteration; no game or data mutation.')
    with a.output.open('x')as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
