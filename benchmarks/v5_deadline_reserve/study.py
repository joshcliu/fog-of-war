"""Play the archived failures to completion and compare with clean-start v5."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.contracts import run as resumed_contract
from benchmarks.obscuro_retention.study import actor
from benchmarks.obscuro_transfer.study import audit_frames


def read(path):
    return json.loads(path.read_text())


def gz(path):
    with gzip.open(path,'rt') as f:return json.load(f)


def write_gz(path,value):
    with gzip.open(path,'xt',compresslevel=2) as f:json.dump(value,f)


def cmd(p,role,seed,log,laboratory=False,rounds=0):
    if role=='frozen':
        c=actor(p,'baseline',seed)
        if rounds:c+=['--rounds',str(rounds)]
    else:
        c=[sys.executable,'-Bu',str(HERE/'player.py'),'--brain',str(ROOT/p['output']/'brain'),
           '--engine',str(ROOT/p['stockfish']),'--role',role,'--seed',str(seed),'--rounds',str(rounds)]
        if laboratory:c.append('--laboratory')
    return c+['--metrics',str(log)]


def build(p,out):
    src=out/'sources';src.mkdir()
    for f in p['hashes']:
        if f.startswith('native/'):shutil.copyfile(ROOT/f,src/Path(f).name)
    for f in ('reserve.hpp','update.inc','contracts.cpp'):
        shutil.copyfile(ROOT/'benchmarks/v5_deep_reserve'/f,src/f)
    s=(ROOT/'benchmarks/deep_clocked_overflow/deep.hpp').read_text()
    assert s.count('const ClockTracker& tracker')==2
    s=s.replace('    void sync(', '    template<class History> void sync(').replace('    std::vector<State> find(','    template<class History> std::vector<State> find(')
    (src/'deep.hpp').write_text(s.replace('const ClockTracker& tracker','const History& tracker').replace('ClockLayer::Boards seen','std::unordered_set<State,Hash> seen'))
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',ROOT/'benchmarks/v5_deep_reserve/reserve.patch'],cwd=src,check=True)
    shutil.copyfile(HERE/'brain.cpp',src/'brain.cpp')
    for name in ('brain','contracts'):
        subprocess.run(['g++','-O3','-std=c++17','-pthread',src/(name+'.cpp'),'-o',out/name],check=True)
    contracts=subprocess.check_output([out/'contracts'],text=True)
    parity={}
    for arm in ('frozen','plain','candidate'):
        log=out/(arm+'.jsonl')
        g=referee.run_match(cmd(p,arm,p['safetySeed'],log,rounds=4),
                            [sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed','483'],max_plies=10)
        assert not g.get('failedSide'),g.get('privateDiagnostics')
        parity[arm]=[{k:t[k] for k in ('move','positions','rootWorlds','strategy','iterations','expansions')}
                     for t in map(json.loads,log.read_text().splitlines())]
    assert len(parity['frozen'])>=3 and parity['frozen']==parity['plain']==parity['candidate']
    return dict(deadline=resumed_contract(out/'brain',ROOT/p['stockfish']),contracts=contracts,parity=parity['frozen'],binary=shared.sha(out/'brain'),sources={f.name:shared.sha(f) for f in src.iterdir()})


def play(p,dest):
    spec=read(dest/'spec.json');stage=spec['stage'];focal=spec['color'];seat=int(focal=='black')
    seed=spec['seed'];out=ROOT/p['output'];archive=None;case=None
    if stage=='continuation':
        case=next(c for c in p['cases'] if c['seed']==seed)
        archive=gz(ROOT/case['path']);old=archive['frames'];boundary=len(old)-1
        assert boundary%2==seat
        old_end=archive.get('outcome',archive)
        assert old_end['failedSide']==focal and old_end['reason']==case['reason']
    else:boundary=0
    arms=[spec['arm'] if j==seat else ('plain' if archive else 'frozen') for j in range(2)]
    seeds=[seed+(j!=seat)*1000000 for j in range(2)]
    if case and case['nativeSeed']!=seed:seeds.reverse()
    if case:assert seeds[seat]==case['nativeSeed']
    colors=('white','black')
    cmds=[cmd(p,a,s,dest/(col+'.jsonl'),bool(archive)) for a,s,col in zip(arms,seeds,colors)]
    events=[];baseclass=shared.isolated_bot(referee.Bot,events)
    class Reconstruct(baseclass):
        def _move(self,remaining):
            ply=getattr(self,'next_ply',int(not self.side))
            self.next_ply=ply+2
            if ply>=boundary:return super()._move(remaining)
            expected=old[ply+1]['move']
            j=int(not self.side)
            assert abs(remaining-old[ply]['clocks'][j])<.00001
            self.send('prefix '+expected)
            actual,_=super()._move(1200)
            if actual!=expected:raise RuntimeError('forced move mismatch')
            return actual,remaining+2.-old[ply+1]['clocks'][j]
    wrapped=shared.limited_bot(Reconstruct,out/'startup-slots',6,dest/'startup.jsonl')
    shared.save(dest/'receipt.json',dict(commands=cmds,seeds=seeds,roles=arms,initialPly=boundary,
                                        focal=focal,brain=shared.sha(out/'brain'),frozen=p['remoteHashes'][p['original']]))
    with patch.object(referee,'Bot',wrapped):
        g=referee.run_match(*cmds,match_id=spec['id'],white_name=arms[0],black_name=arms[1],
                            max_plies=12 if stage=='safety' else 10000)
    write_gz(dest/'replay.json.gz',g);write_gz(dest/'isolation.json.gz',events)
    assert g['result']!='*' and 'startup' not in g['reason'].lower(),g['reason']
    audit_frames(g,12 if stage=='safety' else 10000)
    if archive:assert g['frames'][:boundary+1]==old
    traces={}
    for col in colors:
        f=dest/(col+'.jsonl')
        ts=[json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []
        moves=[fr['move'] for fr in g['frames'][1+int(col=='black')::2]]
        # A freeze at a terminal reply can leave its AFTER-publication telemetry unwritten.
        assert [t['move'] for t in ts[:len(moves)]]==moves[:len(ts)] or (
            len(ts)>len(moves) and [t['move'] for t in ts[:len(moves)]]==moves)
        assert len(moves)-1<=len(ts)<=len(moves)+int(g.get('failedSide')==col), (col,len(moves),len(ts))
        if archive:
            n=len(old[1+int(col=='black')::2])
            assert all(t.get('decisionSource')=='prefix' for t in ts[:n]) and len(ts)>=n
        traces[col]=ts
        if f.exists():shared.compress(f)
    if archive:
        if 'trace' in archive: prior=[t for t in archive['trace'] if t['side']==focal]
        else:
            with gzip.open(ROOT/case['trace'],'rt') as f:prior=list(map(json.loads,f))
        assert [(t['positions'],t['overflowUpdates']) for t in traces[focal][:len(prior)]]==[(t['positions'],t['overflowUpdates']) for t in prior]
    actual=traces[focal][len(g['frames'][:boundary][seat::2]):]
    result=g['result'];failed=g.get('failedSide')
    row=dict(**spec,ok=True,result=result,reason=g['reason'],failedSide=failed,
             points=.5 if result=='1/2-1/2' else float((result=='1-0')==(focal=='white')),
             boundary=boundary,postPlies=len(g['frames'])-1-boundary,
             firstMove=g['frames'][boundary+1]['move'] if len(g['frames'])>boundary+1 else None,
             firstPolicy=actual[0].get('decisionSource') if actual else None,policies=dict(Counter(t.get('decisionSource','frozen') for t in actual)),
             reserveRestores=max((t.get('reserveSuccesses',0) for t in actual),default=0),
             maxReserve=max((t.get('reserveBoards',0) for t in traces[focal]),default=0),
             stale=sum(t.get('discardedStale',0) for t in actual))
    shared.save(dest/'score.json',row)


def run(plan):
    p=read(plan);out=ROOT/p['output'];out.mkdir(exist_ok=False);shutil.copy(plan,out/'protocol.json')
    for f,h in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/f)==h,f
    shared.save(out/'build.json',build(p,out))
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes'];shared.save(out/'allocation.json',alloc)
    slots=out/'startup-slots';slots.mkdir()
    for i in range(6):(slots/str(i)).touch()
    def one(spec,lane):
        if 'paired' in spec:
            arms=[one(job,lane) for job in spec['paired']]
            return dict(ok=True,stage='pair',id=spec['id'],arms=arms)
        dest=out/spec['stage']/spec['id'];dest.mkdir(parents=True);shared.save(dest/'spec.json',spec)
        r=shared.bounded.run_logged([sys.executable,'-Bu',__file__,plan,'--game',dest],dest/'worker',lane,timeout=2400)
        if r['returncode']:raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1400:])
        return read(dest/'score.json')
    def publish(row):
        if 'arms' in row:
            for arm in row['arms']:publish(arm)
            return
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(row),file=f)
        print(row.get('stage'),row.get('id'),row.get('points'),row.get('reason'),row.get('error',''),flush=True)
    def spec(stage,seed,side,arm):
        return dict(stage=stage,id=f'{seed}-{side}-{arm}',seed=seed,color=side,arm=arm)
    safety=shared.schedule([spec('safety',p['safetySeed'],side,'candidate') for side in ('white','black')],alloc['lanes'],one,publish)
    assert all(r['ok'] and not r['failedSide'] for r in safety)
    forks=[]
    for c in p['cases']:
        arms=[spec('continuation',c['seed'],c['side'],arm) for arm in ('plain','candidate')]
        random.Random(c['seed']+720).shuffle(arms)
        forks.append(dict(id=str(c['seed']),paired=arms))
    games=[spec('match',s,side,'candidate') for s in range(p['firstSeed'],p['firstSeed']+25) for side in ('white','black')]
    rng=random.Random(p['firstSeed']);rng.shuffle(forks);rng.shuffle(games)
    print('Qualified',len(alloc['lanes']),'lanes; starting 22 archive continuations and 50 fresh games',flush=True)
    rows=shared.schedule(forks+games,alloc['lanes'],one,publish)
    assert len(rows)==61 and all(r['ok'] for r in rows)
    rows=[arm for r in rows for arm in r.get('arms',[r])]
    assert len(rows)==72
    fresh=[r for r in rows if r['stage']=='match'];pairs={}
    for c in p['cases']:
        pair={r['arm']:r for r in rows if r['stage']=='continuation' and r['seed']==c['seed']}
        assert len(pair)==2
        pairs[c['seed']]=pair
    shared.save(out/'summary.json',dict(fresh=shared.stats(fresh),freshWDL=[sum(x['points']==s for x in fresh) for s in (1,.5,0)],
             freshFailures=dict(Counter('candidate' if r['failedSide']==r['color'] else 'opponent' for r in fresh if r['failedSide'])),
             pairs=pairs))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('plan',type=Path);ap.add_argument('--game',type=Path);args=ap.parse_args()
    if args.game:play(read(args.plan),args.game)
    else:run(args.plan.resolve())
