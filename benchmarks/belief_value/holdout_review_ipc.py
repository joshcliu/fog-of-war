"""Independent complete review of the fresh144game prediction holdout cohort."""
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
    assert not plan['qualification'] and not plan['smoke'] and len(plan['parents'])==144
    assert {s['split'] for s in plan['parents']}=={'validation','test'}
    for split in ('validation','test'):
        assert len({s['family'] for s in plan['parents']if s['split']==split})==36
    progress=json.loads((out/'progress.json').read_text())
    assert progress['status']=='completed' and len(progress['attempts'])==144
    assert all(x['ok'] for x in progress['attempts'])
    component=a.output.with_suffix('.component.json')
    subprocess.run([sys.executable,'-B',str(ROOT/'benchmarks/belief_value/review.py'),
        '--plan',str(a.plan),'--output',str(component),'--partial'],cwd=ROOT,check=True)
    c=json.loads(component.read_text())
    assert c['passed'] and c['parentGames']==144 and not c['smokeGames'] and not c['failures']
    assert not c['closedQualifications'] and c['parentCensored']<=.05*144
    for folder in sorted(out.glob('parents-*')):
        if not folder.is_dir():continue
        drains=json.loads((folder/'ipc-drains.json').read_text())
        for side,drain in drains.items():
            path=folder/(side+'-belief.jsonl');lines=path.read_bytes().splitlines(keepends=True)
            rows=[json.loads(t)for t in(folder/(side+'-metrics.jsonl')).read_text().splitlines()]
            assert drain['complete'] and drain['records']==len(lines)==len(rows)
            assert drain['bytes']==path.stat().st_size and drain['bytes']<=16*1024*1024
            total=0
            for line,row in zip(lines,rows):
                total+=len(line);log=row['beliefLogging']
                assert log['transportBytes']==total and log['storage']=='parent-owned-unix-socket'
    report=dict(passed=True,study=plan['id'],completed=True,parentGames=144,
        parentCensored=c['parentCensored'],privateTurns=c['privateTurns'],maxLoggingSeconds=c['maxLoggingSeconds'],
        localPins=c['localPins'],remotePins=c['remotePins'],forfeits=0,
        rulesPrivateViewsClocksAndProvenancePassed=True,parentRecorderDrainsChecked=True,component=str(component),
        componentSha256=hashlib.sha256(component.read_bytes()).hexdigest(),
        protocolSha256=hashlib.sha256(a.plan.read_bytes()).hexdigest(),modelTrained=False,strengthEvidence=False)
    with a.output.open('x')as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
