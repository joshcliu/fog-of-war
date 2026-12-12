"""Replay two actions at the first known exact-escape intervention and score full continuations."""
from collections import Counter,defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
import random
import shutil
from statistics import fmean
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import gz,read,write_gz

COLORS=('white','black')


def select(p, certificates=None):
    cases=[];excluded=[]
    for s in sorted((ROOT/p['archive']/'match').glob('*/spec.json')):
        d=s.parent;spec=read(s)
        cases_in_game=read(d/'score.json')['switches']
        if not cases_in_game:continue
        first=min(cases_in_game,key=lambda r:r['ply'])
        boundary=first['ply']-1
        assert COLORS[boundary%2]==spec['color']
        valid=True
        for seat,color in enumerate(COLORS):
            n=len(range(seat,boundary,2))
            with gzip.open(d/(color+'.jsonl.gz'),'rt') as f:rows=list(map(json.loads,f))[:n]
            valid &= len(rows)==n and all(r.get('overflowUpdates')==0 and r.get('decisionSource','search')=='search' for r in rows)
        if not valid:
            excluded.append(spec['id']);continue
        case=dict(id=spec['id'],game=spec['id'],seed=spec['seed'],side=spec['color'],archive=str(d.relative_to(ROOT)),
            boundary=boundary,risk=first['original'],escape=first['chosen'],worlds=first['worlds'])
        if certificates is not None:
            cert=certificates[case['game']]
            assert (cert['ply'],cert['original'],cert['chosen'],cert['worlds'])==(
                first['ply'],case['risk'],case['escape'],case['worlds'])
            assert cert['escapeExposedWorlds']==0 and 0<cert['originalExposedWorlds']<=case['worlds']
            case['exposure']=cert['originalExposedWorlds']/case['worlds']
        cases.append(case)
    assert len(cases)==54 and len(excluded)==4
    for i,c in enumerate(cases):c['forkSeed']=p['seedStart']+2*i
    return cases,excluded


def play(p,job):
    c=read(job/'case.json');branch=job.name;seq=c['boundary'];side=c['side'];d=ROOT/c['archive']
    old=gz(d/'replay.json.gz')['frames']
    assert old[seq+1]['move']==c['escape'] and c['escape']!=c['risk']
    cmds=[command(p,'reserve',c['forkSeed']+i,job/(color+'.jsonl'))+['--laboratory'] for i,color in enumerate(COLORS)]
    shared.save(job/'receipt.json',dict(commands=cmds,clockAtFork=old[seq]['clocks'],clockAfterForced=old[seq+1]['clocks'],
        boundary=seq,action=c[branch],roles=['RC1','RC1'],source=c['archive']))
    events=[]
    isolated=shared.isolated_bot(referee.Bot,events)

    class ReplayPrefix(isolated):
        def _move(self,remaining):
            ply=getattr(self,'next_ply',int(not self.side))
            self.next_ply=ply+2
            if ply>seq:return super()._move(remaining)
            who=int(not self.side)
            assert abs(remaining-old[ply]['clocks'][who])<1.e-5
            move=c[branch] if ply==seq else old[ply+1]['move']
            self.send('prefix '+move)
            observed,_=super()._move(1200)
            if observed!=move:raise ValueError(f"forced move mismatch at {ply}")
            return move,remaining+2-old[ply+1]['clocks'][who]

    runners=shared.limited_bot(ReplayPrefix,ROOT/p['output']/'slots',6,job/'startup.jsonl')
    with patch.object(referee,'Bot',runners):
        g=referee.run_match(*cmds,match_id=c['game']+'-'+branch,white_name='RC1',black_name='RC1',max_plies=10000)
    write_gz(job/'replay.json.gz',g);write_gz(job/'isolation.json.gz',events)
    assert g['result']!='*' and 'startup' not in g['reason'].lower()
    audit_frames(g,10000)
    new=g['frames']
    assert len(new)>seq+1 and new[seq+1]['move']==c[branch]
    for i in range(seq+2):
        assert max(abs(x-y) for x,y in zip(new[i]['clocks'],old[i]['clocks']))<1.e-5
        if i<=seq:assert all(new[i][key]==old[i][key] for key in ('board','black','white','move') if key in old[i])
    prefix={}
    for i,color in enumerate(COLORS):
        path=job/(color+'.jsonl')
        ts=list(map(json.loads,path.read_text().splitlines())) if path.exists() else []
        actions=[f['move'] for f in new[1+i::2]]
        assert len(actions)-1<=len(ts)<=len(actions)+int(g.get('failedSide')==color)
        common=min(len(ts),len(actions))
        assert [t['move'] for t in ts[:common]]==actions[:common]
        prefix_n=len(range(i,seq+1,2))
        with gzip.open(d/(color+'.jsonl.gz'),'rt') as f:prior=list(map(json.loads,f))
        minimum=prefix_n-int(color==side and len(new)==seq+2)
        assert len(ts)>=minimum and len(prior)>=prefix_n
        assert all(t['decisionSource']=='prefix' for t in ts[:prefix_n])
        assert all(t['positions']==r['positions'] and t['overflowUpdates']==0 for t,r in zip(ts[:prefix_n],prior))
        # A terminal reply can freeze the telemetry writer after its move reached the referee.
        prefix[color]=[{k:t[k] for k in ('positions','rootWorlds','offPathWorlds','iterations','expansions','strategy')}
            for t in ts[:prefix_n]]
        if path.exists():shared.compress(path)
    result=g['result'];points=.5 if result=='1/2-1/2' else float((result=='1-0')==(side=='white'))
    shared.save(job/'prefix.json',prefix)
    shared.save(job/'score.json',dict(ok=True,game=c['game'],branch=branch,points=points,result=result,failed=g.get('failedSide'),
        reason=g['reason'],plies=len(new)-1-seq,immediate=g['reason']=='King capturable' and len(new)==seq+2))


def paired_stats(rows):
    scores=[r['escape']['points']-r['risk']['points'] for r in rows]
    families=defaultdict(list)
    for r,diff in zip(rows,scores):families[r['seed']].append(diff)
    groups=list(families.values());rng=random.Random(23718072)
    intervals=[]
    for _ in range(5000):
        draw=rng.choices(groups,k=len(groups))
        intervals.append(sum(sum(g) for g in draw)/sum(map(len,draw)))
    intervals.sort()
    return dict(cases=len(rows),families=len(groups),riskPoints=sum(r['risk']['points'] for r in rows),
        escapePoints=sum(r['escape']['points'] for r in rows),gain=fmean(scores),paired95=[intervals[124],intervals[4874]],
        better=sum(d>0 for d in scores),worse=sum(d<0 for d in scores),tied=scores.count(0),
        forfeits=sum(bool(r[b]['failed']) for r in rows for b in ('risk','escape')),
        actualImmediate=sum(r['risk']['immediate'] for r in rows))


def run(path):
    p=read(path);out=ROOT/p['output'];out.mkdir(exist_ok=False);shutil.copyfile(path,out/'protocol.json')
    for n,d in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/n)==d,n
    certs=read(ROOT/p['exposures'])['cases']
    certificates={c['game']:c for c in certs}
    cases,excluded=select(p,certificates)
    assert len(certs)==len(certificates)==len(cases)
    shared.save(out/'selection.json',dict(cases=cases,excluded=excluded))
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers']);shared.bounded.LANES=alloc['lanes']
    shared.save(out/'allocation.json',alloc)
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()

    def pair(c,lane):
        dest=out/'pairs'/c['game']
        order=['risk','escape']
        random.Random(c['forkSeed']).shuffle(order)
        record=dict(ok=True,id=c['game'],seed=c['seed'],exposure=c['exposure'],side=c['side'])
        hist=[]
        for branch in order:
            job=dest/branch;job.mkdir(parents=True,exist_ok=False)
            shared.save(job/'case.json',c)
            done=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--game',job],job/'worker',lane,timeout=2100)
            if done['returncode']:raise RuntimeError((job/'worker/stderr.txt').read_text()[-1500:])
            record[branch]=read(job/'score.json')
            hist.append(read(job/'prefix.json'))
        for i,color in enumerate(COLORS):
            n=len(range(i,c['boundary']+1,2))
            a,b=hist[0][color],hist[1][color]
            assert min(len(a),len(b))>=n-1 and a[:min(len(a),len(b))]==b[:min(len(a),len(b))],(c['game'],color)
        assert not record['escape']['immediate']
        shared.save(dest/'paired.json',record)
        return record

    def publish(r):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(r),file=f)
        print(r.get('id'),r.get('risk',{}).get('points'),r.get('escape',{}).get('points'),r.get('error',''),flush=True)
    # Two short-prefix families qualify the exact methodology, and count once.
    pilot=[min((c for c in cases if c['side']==color),key=lambda c:(c['boundary'],c['game'])) for color in COLORS]
    remaining=[c for c in cases if c not in pilot]
    random.Random(p['seedStart']).shuffle(remaining)
    records=[]
    for stage in (pilot,remaining):
        rows=shared.schedule(stage,alloc['lanes'],pair,publish)
        assert len(rows)==len(stage) and all(r['ok'] for r in rows)
        records.extend(rows)
    groups={'all':records,'higherExposure':[r for r in records if r['exposure']>=.1],
            'lowerExposure':[r for r in records if r['exposure']<.1]}
    summary={k:paired_stats(v) for k,v in groups.items() if v}
    high=summary.get('higherExposure',{})
    summary['testConditionalPolicy']=bool(high and high['cases']>=12 and high['gain']>=.10 and
                          high['paired95'][0]>0 and summary['all']['forfeits']==0)
    shared.save(out/'summary.json',summary)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:play(read(path),Path(sys.argv[3]))
    else:run(path)
