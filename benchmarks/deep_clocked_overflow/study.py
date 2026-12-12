"""Run one paired comparison on each of the 32 archived first overflows."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.deep_clocked_overflow.build import build, HERE
from benchmarks.clocked_overflow.study import qualify
from benchmarks.paper_clock import study as shared


def summarize(rows):
    totals = {k:Counter() for k in ('clocked','deep')}
    transitions = Counter()
    diffs=[]
    for r in rows:
        a,b=sorted(r['arms'],key=lambda x:x['arm'])
        transitions[f"{a['points']} to {b['points']}"]+=1
        diffs.append(b['points']-a['points'])
        for x in (a,b):
            t=totals[x['arm']]
            for k in ('points','turns','fallback','attempts','found','searched','deepSeconds'):
                t[k]+=x[k]
            t[{0:'losses',.5:'draws',1:'wins'}[x['points']]]+=1
            if x['failedSide']==r['focal']:t['focal '+x['reason']]+=1
            elif x['failedSide']:t['opponent '+x['reason']]+=1
    rng=random.Random(525191)
    boots=sorted(sum(rng.choices(diffs,k=len(rows)))/len(rows) for _ in range(10000))
    return dict(pairs=len(rows),totals=totals,transitions=transitions,
                pointGain=sum(diffs),paired95=[boots[249],boots[9749]])


def run(path):
    p=json.loads(path.read_text());out=ROOT/p['output']
    out.mkdir(exist_ok=False);shutil.copyfile(path,out/'protocol.json')
    for name,digest in (p['hashes']|p['remoteHashes']).items():
        if shared.sha(ROOT/name)!=digest:raise RuntimeError('Input hash mismatch: '+name)
    shared.save(out/'build.json',build(out))
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes']
    shared.save(out/'allocation.json',alloc)
    checks=qualify(p,out)
    binary=out/'deep-test'
    subprocess.run(['g++','-std=c++17','-O2','-pthread','-I',str(out/'sources'),str(HERE/'deep_test.cpp'),'-o',str(binary)],check=True)
    checks['deepOracle']=subprocess.check_output([binary],text=True).strip()
    # Check the active control directly against the saved previous executable.
    from benchmarks.clocked_overflow.family import read_gz
    fixture=ROOT/p['safetyOrigin'];g=read_gz(fixture/'branch-1.json.gz')
    snap=json.loads((fixture/'fork.json').read_text());spec=json.loads((fixture/'spec.json').read_text())
    side=snap['focal'];seat=int(side=='black')
    wire=['fow',('b' if seat else 'w')+' 180 2']
    for i,frame in enumerate(g['frames'][:-1]):
        wire.append(frame[side])
        if i%2==seat:wire.append('180')
    def play(exe, flags):
        command=[str(exe),'--mode','reference','--paper-v2','--clock-belief','--serial','--rounds','4',
                 '--worlds','32','--capacity','64','--overflow-sample','16','--engine',p['stockfish'],
                 '--seed',str(spec['seed']+seat*1000000),*flags]
        return subprocess.run(command,input='\n'.join(wire)+'\n',text=True,capture_output=True,check=True,timeout=240).stdout.splitlines()
    frozen=play(ROOT/p['clockedBinary'],[])
    assert frozen==checks['publicProtocol']['on']==play(out/'obscuro-clock',['--deep-first'])
    checks['frozenClockedFixedWork']=frozen
    shared.save(out/'contracts.json',checks)
    def one(spec,lane):
        dest=out/spec['stage']/str(spec['seed']);dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/'spec.json',spec)
        run=shared.bounded.run_logged([sys.executable,'-Bu',HERE/'family.py',path,dest/'spec.json'],dest/'worker',lane,timeout=5400)
        if run['returncode']:
            return dict(ok=False,seed=spec['seed'],stage=spec['stage'],error=(dest/'worker/stderr.txt').read_text()[-2000:])
        return json.loads((dest/'score.json').read_text())
    def publish(row):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(row),file=f)
        print(row['stage'],row['seed'],[(x['arm'],x['points'],x['fallback']) for x in row.get('arms',[])],row.get('error',''),flush=True)
    safe=dict(stage='safety',seed=spec['seed'],origin=p['safetyOrigin'],cap=64,roots=32,
              baseWidth=16,width=32,steps=1,rounds=4,limit=11)
    receipt=one(safe,0);publish(receipt);assert receipt['ok'],receipt
    base=Path(p['previous'])/'origins'
    assert sorted(int(f.parent.name) for f in (ROOT/base).glob('*/fork.json'))==p['seeds']
    specs=[dict(stage='pairs',seed=s,origin=str(base/str(s)),cap=4000000,roots=256,baseWidth=262144,
                width=524288,rounds=0,steps=2**64-1,limit=800) for s in p['seeds']]
    print('Qualified; starting',len(specs),'pairs on',len(alloc['lanes']),'lanes.',flush=True)
    rows=shared.schedule(specs,alloc['lanes'],one,publish)
    assert len(rows)==len(specs) and all(r['ok'] for r in rows)
    shared.save(out/'summary.json',summarize(rows))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan',required=True,type=Path)
    run(ap.parse_args().plan.resolve())
