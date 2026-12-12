"""Terminal audit of the separate buffered logger qualification, not a corpus."""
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
    assert json.loads((out/'storage-contracts.json').read_text())['passed']
    contract=json.loads((out/'shutdown-contract.json').read_text());assert contract['passed']
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in contract['hashes'].items())
    component=a.output.with_suffix('.component.json')
    subprocess.run([sys.executable,'-B',str(ROOT/'benchmarks/belief_value/review.py'),
        '--plan',str(a.plan),'--output',str(component),'--partial'],cwd=ROOT,check=True)
    checked=json.loads(component.read_text())
    assert checked['passed'] and checked['parentGames']==0 and checked['smokeGames']==24
    assert len(checked['closedQualifications'])==8 and not checked['failures']
    assert checked['maxLoggingSeconds']<=.05
    for folder in out.glob('smoke-*'):
        for path in folder.glob('*-metrics.jsonl'):
            for line in path.read_text().splitlines():
                row=json.loads(line);log=row.get('beliefLogging')
                if log:
                    assert log['storage']=='memory-until-close' and log['bufferBytes']<=16*1024*1024
                    assert 0<=log['cpuSeconds']<=log['seconds']+.005
    report=dict(passed=True,study=plan['id'],completed=True,fixedWorkParityCases=8,
        shortGames=24,loggedDecisions=checked['privateTurns'],maxLoggingSeconds=checked['maxLoggingSeconds'],
        localPins=checked['localPins'],remotePins=checked['remotePins'],
        storageAndSigtermContractsPassed=True,rulesPrivateViewsClocksAndProvenancePassed=True,
        component=str(component),componentSha256=hashlib.sha256(component.read_bytes()).hexdigest(),
        protocolSha256=hashlib.sha256(a.plan.read_bytes()).hexdigest(),
        modelTrained=False,strengthEvidence=False,automaticCorpus=False)
    with a.output.open('x')as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
