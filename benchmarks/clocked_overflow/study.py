"""Paired 524k continuations on every archived overflowing origin."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.clocked_overflow.build import build
from benchmarks.paper_clock import study as shared


def summarize(rows):
    stats={};transition=Counter();deltas=[]
    for r in rows:
        a,b=sorted(r['arms'],key=lambda x:x['arm']=='clocked')
        transition[f"{a['points']} to {b['points']}"]+=1;deltas.append(b['points']-a['points'])
        for x in (a,b):
            s=stats.setdefault(x['arm'],Counter());s['points']+=x['points'];s['games']+=1
            s[{1:'wins',.5:'draws',0:'losses'}[x['points']]]+=1
            if x['failedSide']==r['focal']:
                s['focalForfeits']+=1;s[x['reason']]+=1
            elif x['failedSide']:s['opponentForfeits']+=1
            for k in ('completedFullTurns','witnessTurns','fallbackTurns','commits','resumed'):s[k]+=x[k]
    rng=random.Random(68190524);n=len(rows)
    boots=sorted(sum(rng.choices(deltas,k=n))/n for _ in range(10000))
    return dict(pairs=n,arms=stats,transitions=transition,pointChange=sum(deltas),
                gainPerGame=sum(deltas)/n,paired95=[boots[249],boots[9749]])


def qualify(p,out):
    src=out/'sources';fixture=ROOT/p['safetyOrigin']
    with gzip.open(fixture/'branch-1.json.gz','rt') as f:game=json.load(f)
    spec=json.loads((fixture/'spec.json').read_text())
    checkpoint=json.loads((fixture/'fork.json').read_text())
    side=checkpoint['focal'];seat=int(side=='black')
    stream=[side]
    for i,frame in enumerate(game['frames'][:-1]):
        stream.append(frame[side])
        if i%2==seat:stream.append('move '+game['frames'][i+1]['move'])
    test=out/'layer-test'
    subprocess.run(['g++','-std=c++17','-O2','-pthread','-I',str(src),'benchmarks/clocked_overflow/layer_test.cpp','-o',str(test)],check=True)
    r=subprocess.run([str(test)],input='\n'.join(stream)+'\n',capture_output=True,text=True,check=True)
    # Public bot protocol, including control with feature switched off. Distinct
    # bottom-k salt in the layer test above also exercises duplicate histories.
    streams={}
    for label,binary,flags in [('frozen',ROOT/p['original'],[]),('off',out/'obscuro-clock',[]),
                               ('on',out/'obscuro-clock',['--clock-belief'])]:
        cmd=[str(binary),'--mode','reference','--paper-v2','--serial','--rounds','4','--worlds','32',
             '--capacity','64','--overflow-sample','16','--engine',p['stockfish'],
             '--seed',str(spec['seed']+seat*1000000),'--metrics',str(out/(label+'.jsonl')),*flags]
        wire=['fow',('b' if seat else 'w')+' 180 2']
        for i,frame in enumerate(game['frames'][:-1]):
            wire.append(frame[side])
            if i%2==seat:wire.append('180')
        q=subprocess.run(cmd,input='\n'.join(wire)+'\n',capture_output=True,text=True,check=True,timeout=240)
        streams[label]=q.stdout.splitlines()
    assert streams['off']==streams['on']==streams['frozen']
    on=[json.loads(l) for l in (out/'on.jsonl').read_text().splitlines()]
    assert any(t.get('clockPolicy')=='full' for t in on)
    return dict(orderedEndpoints=r.stdout.strip(),publicProtocol=streams,clockedFullyCaughtUp=True)


def run(path):
    p=json.loads(path.read_text());out=ROOT/p['output'];out.mkdir(exist_ok=False);shutil.copyfile(path,out/'protocol.json')
    for name,digest in (p['hashes']|p['remoteHashes']).items():
        if shared.sha(ROOT/name)!=digest:raise RuntimeError('Input hash mismatch: '+name)
    shared.save(out/'build.json',build(out))
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers']);shared.bounded.LANES=alloc['lanes']
    shared.save(out/'allocation.json',alloc)
    shared.save(out/'contracts.json',qualify(p,out))
    def one(spec,lane):
        dest=out/spec['stage']/str(spec['seed']);dest.mkdir(parents=True,exist_ok=False);shared.save(dest/'spec.json',spec)
        receipt=shared.bounded.run_logged([sys.executable,'-Bu','benchmarks/clocked_overflow/family.py',path,dest/'spec.json'],
                                         dest/'worker',lane,timeout=5400)
        if receipt['returncode']:
            return dict(ok=False,seed=spec['seed'],stage=spec['stage'],error=(dest/'worker/stderr.txt').read_text()[-1600:])
        return json.loads((dest/'score.json').read_text())
    def publish(row):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(row),file=f)
        print(row['stage'],row['seed'],[(a['arm'],a['points'],a['reason']) for a in row.get('arms',[])],row.get('error',''),flush=True)
    old=json.loads((ROOT/p['safetyOrigin']/'spec.json').read_text())
    safe=dict(stage='safety',seed=old['seed'],origin=p['safetyOrigin'],cap=64,roots=32,baseWidth=16,width=32,
              steps=1,rounds=4,limit=11)
    receipt=one(safe,0);publish(receipt);assert receipt['ok'],receipt
    roots=ROOT/p['previous']/'origins'
    origins=sorted(f.parent for f in roots.glob('*/fork.json'))
    assert [int(d.name) for d in origins]==p['seeds']
    specs=[dict(stage='pairs',seed=int(d.name),origin=str(d.relative_to(ROOT)),cap=4000000,roots=256,
                baseWidth=262144,width=524288,rounds=0,steps=2**64-1,limit=800) for d in origins]
    print('Release parity and forced resume passed. Starting',len(specs),'archived fork pairs on',len(alloc['lanes']),'lanes.',flush=True)
    rows=shared.schedule(specs,alloc['lanes'],one,publish)
    if len(rows)!=len(specs) or not all(r['ok'] for r in rows):raise RuntimeError('Incomplete paired study; inspect original evidence')
    shared.save(out/'summary.json',summarize(rows))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan',required=True,type=Path);run(ap.parse_args().plan.resolve())
