"""Play the registered opponent-information counterpart expansion against both frozen parents."""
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
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve.ablation import command as native_command
from benchmarks.v5_deadline_reserve.study import read,write_gz
from benchmarks.v5_deadline_reserve.contracts import run as interruption
from benchmarks.rc1_paired_replies.build import build

SIDES=('white','black')


def command(p,role,seed,log,rounds=0,enabled=True):
    cmd=native_command(p,role,seed,log,rounds)
    return (['/usr/bin/env','FOGITOS_PAIRED_REPLIES='+str(int(enabled))]+cmd) if role=='candidate' else cmd


def qualify(p,out):
    assert read(ROOT/p['diagnostic'])['authorizePairedExpansion']
    build((ROOT/p['reserveBrain']).parent,out)
    parity={}
    for role in ('reserve','candidate'):
        log=out/(role+'.jsonl')
        g=referee.run_match(command(p,role,p['safetySeed'],log,4,False),
            [sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed','483'],max_plies=10)
        assert not g.get('failedSide')
        with log.open() as f:rows=list(map(json.loads,f))
        assert len(rows)>=3 and not any('partnerAttempts' in r for r in rows)
        parity[role]=[{k:r[k] for k in ('move','positions','strategy','rootWorlds','iterations','expansions')} for r in rows]
    assert parity['candidate']==parity['reserve']
    shared.save(out/'qualification.json',dict(parity=parity,deadline=interruption(out/'brain',ROOT/p['stockfish'])))


def game(p,d):
    spec=read(d/'spec.json');seat=SIDES.index(spec['color'])
    roles=[spec['opponent']]*2;roles[seat]='candidate'
    commands=[command(p,r,spec['seed']+int(i!=seat)*1000000,d/(SIDES[i]+'.jsonl')) for i,r in enumerate(roles)]
    shared.save(d/'receipt.json',dict(roles=roles,commands=commands,clock=[180,2]))
    events=[]
    wrapper=shared.limited_bot(shared.isolated_bot(referee.Bot,events),ROOT/p['output']/'slots',6,d/'startup.jsonl')
    limit=12 if spec['stage']=='safety' else 10000
    with patch.object(referee,'Bot',wrapper):
        g=referee.run_match(*commands,match_id=spec['id'],white_name=roles[0],black_name=roles[1],max_plies=limit)
    write_gz(d/'replay.json.gz',g);write_gz(d/'isolation.json.gz',events)
    audit_frames(g,limit)
    assert 'startup' not in g['reason'].lower()
    focal=[]
    for i,side in enumerate(SIDES):
        path=d/(side+'.jsonl')
        ts=list(map(json.loads,path.read_text().splitlines())) if path.exists() else []
        actions=[f['move'] for f in g['frames'][1+i::2]];n=min(len(ts),len(actions))
        assert len(actions)-1<=len(ts)<=len(actions)+int(g.get('failedSide')==side)
        assert [r['move'] for r in ts[:n]]==actions[:n]
        measured=[r for r in ts if 'partnerAttempts' in r]
        if i==seat:
            assert all(r['decisionSource']!='search' or 'partnerAttempts' in r for r in ts)
            assert all(0<=r['partnerExpanded']<=r['partnerSelected']<=r['partnerLookups']<=r['partnerAttempts']//4 for r in measured)
            focal=ts
        else:assert not measured
        if path.exists():shared.compress(path)
    result=g['result'];points=.5 if result=='1/2-1/2' else float((result=='1-0')==(seat==0))
    shared.save(d/'score.json',dict(**spec,ok=True,points=points,result=result,failed=g.get('failedSide'),reason=g['reason'],
        reached=sum(r.get('partnerExpanded',0)>0 for r in focal),expansions=sum(r.get('partnerExpanded',0) for r in focal),
        lookupSeconds=sum(r.get('partnerSeconds',0.) for r in focal),decisions=dict(Counter(r['decisionSource'] for r in focal))))


def run(path):
    p=read(path);out=ROOT/p['output'];out.mkdir(exist_ok=False);shutil.copyfile(path,out/'protocol.json')
    for name,h in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/name)==h,name
    qualify(p,out);alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers']);shared.save(out/'allocation.json',alloc)
    shared.bounded.LANES=alloc['lanes'];(out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()
    def one(s,lane):
        dest=out/s['stage']/s['id'];dest.mkdir(parents=True,exist_ok=False);shared.save(dest/'spec.json',s)
        done=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--game',dest],dest/'worker',lane,timeout=1800)
        if done['returncode']:raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1200:])
        return read(dest/'score.json')
    def publish(r):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(r),file=f)
        print(r.get('id'),r.get('points'),r.get('expansions'),r.get('error',''),flush=True)
    for stage in ('safety','match'):
        first=p['safetySeed'] if stage=='safety' else p['firstSeed'];count=1 if stage=='safety' else 25
        specs=[dict(stage=stage,id=f'{op}-{s}-{c}',seed=s,color=c,opponent=op) for op in ('reserve','frozen') for s in range(first,first+count) for c in SIDES]
        random.Random(first).shuffle(specs)
        rows=shared.schedule(specs,alloc['lanes'],one,publish)
        assert len(rows)==len(specs) and all(r['ok'] for r in rows)
        if stage=='safety':
            assert not any(r['failed'] for r in rows)
            if not any(r['expansions'] for r in rows):
                shared.save(out/'summary.json',dict(advance=False,stopped='no paired expansions in safety',safety=rows));return
    summary={}
    for op in ('reserve','frozen'):
        panel=[r for r in rows if r['opponent']==op]
        assert len({(r['seed'],r['color']) for r in panel})==50
        summary[op]=dict(**shared.stats([dict(r,failedSide=r['failed']) for r in panel]),appliedGames=sum(r['reached']>0 for r in panel),
            expanded=sum(r['expansions'] for r in panel),wdl=[sum(r['points']==x for r in panel) for x in (1,.5,0)],
            ownForfeits=sum(r['failed']==r['color'] for r in panel),onBoardGames=sum(not r['failed'] for r in panel),
            onBoardPoints=sum(r['points'] for r in panel if not r['failed']))
    summary['advance']=summary['frozen']['points']>=30 and summary['reserve']['points']>=28 and summary['reserve']['paired95'][0]>.5 and all(
        g['appliedGames']>=25 and g['ownForfeits']==0 and g['onBoardPoints']>g['onBoardGames']/2 for g in summary.values())
    shared.save(out/'summary.json',summary)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)==2:run(path)
    else:game(read(path),Path(sys.argv[3]))
