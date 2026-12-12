"""Measure the risk of the played move using every world in exact private beliefs."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main(cases_path, match, output):
    cases=json.loads(cases_path.read_text())
    source=ROOT/'results/sketch5-obscuro-transfer-2026-11-18-v1/source/native'
    with tempfile.TemporaryDirectory() as d:
        probe=Path(d)/'probe'
        subprocess.run(['c++','-O3','-std=c++17','-pthread',source/'obscuro.cpp','-o',probe],check=True)
        audit=dict(source={k.name:digest(k) for k in source.iterdir() if k.is_file()},
                   replayStudy=str(match),input=digest(cases_path),cases=[])
        for label,group in cases.items():
            for e in group['examples']:
                if e['source'] not in ('search','native'):
                    continue
                dest=match/e['id']
                with gzip.open(dest/(e['side']+'.jsonl.gz'),'rt') as f: trace=list(map(json.loads,f))
                if any(r.get('overflowUpdates',0) for r in trace):
                    continue
                with gzip.open(dest/'replay.json.gz','rt') as f:frames=json.load(f)['frames']
                side=e['side'];seat=int(side=='black')
                instructions=[side]
                for i,frame in enumerate(frames[:-1]):
                    instructions.append('observe '+frame[side])
                    if i%2==seat:
                        instructions.append('update '+str(frame['clocks'][seat]))
                        if i<len(frames)-2:
                            instructions.append('move '+frames[i+1]['move'])
                instructions.append('risks')
                receipt=json.loads((dest/'receipt.json').read_text())
                seed=receipt['seeds'][seat]
                cmd=[probe,'--mode','reference','--paper-v2','--capacity','4000000','--overflow-sample','262144',
                     '--worlds','256','--seconds','1','--seed',str(seed),'--probe','transfer-replay']
                raw=subprocess.run(cmd,input='\n'.join(instructions)+'\n',capture_output=True,text=True,check=True)
                *updates, risks=map(json.loads,raw.stdout.splitlines())
                assert len(updates)==len(trace)
                assert all(row['positions']==u['positions'] and u['overflow']==0 for row,u in zip(trace,updates))
                chosen=e['action'];count=updates[-1]['positions']
                assert chosen in risks and 0<risks[chosen]<=count
                assert all(0<=v<=count for v in risks.values())
                audit['cases'].append(dict(game=e['id'],role=label.split('/')[-1],side=side,move=chosen,
                    worlds=count,playedLosses=risks[chosen],minimumLosses=min(risks.values()),riskCounts=risks,
                    solverPolicy=trace[-1].get('strategy'),actualSafeCount=e['safeLegalCount']))
    with output.open('x') as f:json.dump(audit,f,indent=2);f.write('\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('cases','match','out'):ap.add_argument(name,type=Path)
    args=ap.parse_args()
    main(args.cases,args.match,args.out)
