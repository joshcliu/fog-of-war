"""Evaluate a dormant reserve on the original submitted v5 playing path."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.obscuro_retention import study as retention
from benchmarks.paper_clock import study as shared
from benchmarks.obscuro_transfer.study import read_json


def actor(p,arm,seed):
    argv=retention_base(p,'baseline',seed)
    if arm=='deep':
        argv[0]=str(ROOT/p['output']/'obscuro')
        argv.append('--deep-reserve')
    return argv


retention_base=retention.actor


def build(p,out):
    src=out/'sources';src.mkdir()
    for name in p['hashes']:
        if name.startswith('native/'):shutil.copyfile(ROOT/name,src/Path(name).name)
    for name in ('reserve.hpp','update.inc','contracts.cpp'):shutil.copyfile(HERE/name,src/name)
    # Reuse the qualified DFS verbatim apart from its two type bindings.
    dfs=(ROOT/'benchmarks/deep_clocked_overflow/deep.hpp').read_text()
    assert dfs.count('const ClockTracker& tracker')==2 and dfs.count('ClockLayer::Boards seen')==1
    dfs=dfs.replace('    void sync(', '    template<class History> void sync(')
    dfs=dfs.replace('    std::vector<State> find(', '    template<class History> std::vector<State> find(')
    (src/'deep.hpp').write_text(dfs.replace('const ClockTracker& tracker','const History& tracker').replace('ClockLayer::Boards seen','std::unordered_set<State,Hash> seen'))
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',HERE/'reserve.patch'],cwd=src,check=True)
    checks={}
    for name in ('obscuro','contracts','tests'):
        subprocess.run(['g++','-std=c++17','-O3','-pthread',src/(name+'.cpp'),'-o',out/name],check=True)
        if name!='obscuro':
            checks[name]=subprocess.check_output([out/name],text=True)
    import referee
    parity={}
    for label in ('baseline','off','deep'):
        argv=actor(p,'deep' if label=='deep' else 'baseline',p['safetySeed'])
        if label=='off':argv[0]=str(out/'obscuro')
        log=out/(label+'.jsonl')
        game=referee.run_match(argv+['--rounds','8','--metrics',str(log)],
                     [sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed','966'],max_plies=10)
        assert not game.get('failedSide')
        parity[label]=[{k:t[k] for k in ('positions','move','strategy','rootWorlds','iterations','expansions')}
                       for t in map(json.loads,log.read_text().splitlines())]
    assert len(parity['baseline'])>=2 and parity['off']==parity['baseline']==parity['deep']
    shared.save(out/'build.json',dict(checks=checks,parity=parity['baseline'],binary=shared.sha(out/'obscuro'),
                frozen=shared.sha(ROOT/p['original']),source={f.name:shared.sha(f) for f in src.iterdir()}))


def game(p,dest):
    spec=read_json(dest/'spec.json')
    with patch.object(retention,'actor',actor),patch.dict(retention.WIDTH,{'deep':262144}):
        retention.game(p,dest)
    receipt=read_json(dest/'receipt.json')
    receipt['binaryBySide']={s:shared.sha(Path(cmd[0])) for s,cmd in receipt['commands'].items()}
    shared.save(dest/'receipt.json',receipt)
    row=read_json(dest/'score.json');side=spec['color']
    with gzip.open(dest/'replay.json.gz','rt') as f:g=json.load(f)
    with gzip.open(dest/(side+'.jsonl.gz'),'rt') as f:ts=list(map(json.loads,f))
    row['restored']=max((t['reserveSuccesses'] for t in ts),default=0)
    errors=str(g.get('privateDiagnostics',{}).get(side,{}))
    row['failedRecovery']=row['failedSide']==side and 'empty after deep reserve' in errors
    row['attempts']=row['restored']+int(row['failedRecovery'])
    shared.save(dest/'score.json',row)


def diagnostic(p,spec,dest,lane):
    c=p['cases'][spec['case']]
    with gzip.open(ROOT/c['path'],'rt') as f:g=json.load(f)
    seat=int(c['side']=='black');side=c['side'];seed=c['seed']+seat*1000000
    frames=g['frames'];assert g['outcome']['failedSide']==side and g['outcome']['reason']=='Native belief: empty'
    wire=[side]
    for i,frame in enumerate(frames):
        wire.append(frame[side])
        if i%2==seat:
            wire.append('update '+str(frame['clocks'][seat]))
            if i+1<len(frames):wire.append('move '+frames[i+1]['move'])
    argv=actor(p,'deep',seed)+['--probe','reserve-stream']
    run=shared.bounded.run_logged(argv,dest/'worker',lane,timeout=1200,input_text='\n'.join(wire)+'\n')
    trace=list(map(json.loads,(dest/'worker/stdout.txt').read_text().splitlines()))
    original=[t for t in g['trace'] if t['side']==side]
    assert [(t['positions'],t['overflow']) for t in trace[:len(original)]]==[(t['positions'],t['overflowUpdates']) for t in original]
    assert not any(t['recovered'] for t in trace[:len(original)])
    error=(dest/'worker/stderr.txt').read_text()
    ok=run['returncode']==0
    assert len(trace)==len(original)+int(ok)
    if ok:assert trace[-1]['recovered']==1
    else:assert 'Native belief: empty after deep reserve' in error,error
    return dict(**spec,ok=True,rescued=ok,positions=trace[-1]['positions'] if ok else 0,stderr=error[-350:])


def run(path):
    p=read_json(path);out=ROOT/p['output'];out.mkdir(exist_ok=False);shutil.copy(path,out/'protocol.json')
    for name,h in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/name)==h,name
    build(p,out)
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes'];shared.save(out/'allocation.json',alloc)
    slots=out/'startup-slots';slots.mkdir()
    for i in range(4):(slots/str(i)).touch()
    def one(spec,lane):
        dest=out/spec['stage']/spec['id'];dest.mkdir(parents=True,exist_ok=False);shared.save(dest/'spec.json',spec)
        if spec['stage']=='diagnostic':
            r=diagnostic(p,spec,dest,lane);shared.save(dest/'score.json',r);return r
        cmd=[sys.executable,'-Bu',__file__,'--plan',str(path),'--game',str(dest)]
        rc=shared.bounded.run_logged(cmd,dest/'worker',lane,timeout=1800)
        if rc['returncode']:raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1800:])
        return read_json(dest/'score.json')
    def publish(r):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(r),file=f)
        print(r['stage'],r['id'],r.get('points'),r.get('rescued'),r.get('reason',''),flush=True)
    def games(stage,start,n):
        return [dict(stage=stage,id=f'{seed}-{side}',seed=seed,color=side,panel='deep')
                for seed in range(start,start+n) for side in ('white','black')]
    safes=shared.schedule(games('safety',p['safetySeed'],1),alloc['lanes'],one,publish)
    assert all(r['ok'] and not r['failedSide'] for r in safes)
    jobs=games('match',p['firstSeed'],12)+[dict(stage='diagnostic',id=str(c['seed']),case=i) for i,c in enumerate(p['cases'])]
    random.Random(p['firstSeed']).shuffle(jobs)
    print('Qualified. Starting',len(jobs),'tasks on',len(alloc['lanes']),'lanes',flush=True)
    rows=shared.schedule(jobs,alloc['lanes'],one,publish)
    assert len(rows)==len(jobs) and all(r['ok'] for r in rows)
    games=[r for r in rows if r['stage']=='match'];diags=[r for r in rows if r['stage']=='diagnostic']
    shared.save(out/'summary.json',dict(**shared.stats(games),
                wdl=[sum(r['points']==v for r in games) for v in (1,.5,0)],
                activatedOverflow=sum(r['overflow']>0 for r in games),
                restoredGames=sum(r['restored']>0 for r in games),failedRecovery=sum(r['failedRecovery'] for r in games),
                candidateForfeits=sum(r['failedSide']==r['color'] for r in games),diagnostics=diags))


if __name__=='__main__':
    arg=argparse.ArgumentParser();arg.add_argument('--plan',required=True,type=Path);arg.add_argument('--game',type=Path)
    args=arg.parse_args()
    if args.game:game(read_json(args.plan),args.game)
    else:run(args.plan.resolve())
