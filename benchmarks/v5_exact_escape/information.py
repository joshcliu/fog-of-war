"""Audit the value of knowing one hidden square on exact, uncompressed terminal beliefs."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
DATA=ROOT/'results/local-deadline-reserve-terminal-beliefs-2026-11-19.json'
OUTPUT=ROOT/'results/local-rc1-private-action-information-2026-11-19.json'


def main():
    previous=json.loads(DATA.read_text())
    source=ROOT/'results/sketch5-obscuro-transfer-2026-11-18-v1/source/native'
    with tempfile.TemporaryDirectory() as d:
        target=Path(d)/'native'
        shutil.copytree(source,target)
        for name,digest in previous['source'].items():
            assert hashlib.sha256((target/name).read_bytes()).hexdigest()==digest
        cpp=target/'obscuro.cpp'
        code=cpp.read_text();anchor='    if(kind=="transfer-replay"){'
        assert code.count(anchor)==1
        cpp.write_text(code.replace(anchor,(HERE/'information.inc').read_text()+'\n'+anchor))
        probe=Path(d)/'probe'
        subprocess.run(['c++','-O3','-std=c++17','-pthread',cpp,'-o',probe],check=True)
        rows=[]
        for case in previous['cases']:
            directory=ROOT/previous['replayStudy']/case['game']
            seat=int(case['side']=='black')
            with gzip.open(directory/'replay.json.gz','rt') as f: frames=json.load(f)['frames']
            with gzip.open(directory/(case['side']+'.jsonl.gz'),'rt') as f: trace=list(map(json.loads,f))
            seed=json.loads((directory/'receipt.json').read_text())['seeds'][seat]
            lines=[case['side']]
            for i,frame in enumerate(frames[:-1]):
                lines.append('observe '+frame[case['side']])
                if i%2==seat:
                    lines.append('update '+str(frame['clocks'][seat]))
                    if i+2<len(frames):lines.append('move '+frames[i+1]['move'])
            cmd=[probe,'--mode','reference','--paper-v2','--worlds','256','--seconds','1',
                 '--capacity','4000000','--overflow-sample','262144','--seed',str(seed),'--probe','action-information']
            raw=subprocess.run(cmd,input='\n'.join(lines+['information'])+'\n',text=True,capture_output=True,check=True)
            *updates,r=map(json.loads,raw.stdout.splitlines())
            assert len(updates)==len(trace) and all(t['positions']==u['positions'] and u['overflow']==0 for t,u in zip(trace,updates))
            assert r['all']==case['riskCounts'] and r['commonMin']==case['minimumLosses'] and r['worlds']==case['worlds']
            best=min(r['bySquare'].values(),default=r['commonMin'])
            rows.append(dict(game=case['game'],role=case['role'],side=case['side'],worlds=r['worlds'],played=case['playedLosses'],
                             bestCommon=r['commonMin'],fullInformation=r['unavoidable'],bestSingleSquare=best,
                             bestSquares=sorted(k for k,v in r['bySquare'].items() if v==best and best<r['commonMin']),
                             afterEachReveal=r['bySquare']))
    with OUTPUT.open('x') as f:
        json.dump(dict(inputSha256=hashlib.sha256(DATA.read_bytes()).hexdigest(),cases=rows),f,indent=2);f.write('\n')


if __name__=='__main__':
    main()
