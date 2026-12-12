"""Compare latest-reply priors against their two frozen playing controls."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.rc1_reply_posterior.integration import adapt
from benchmarks.v5_deadline_reserve.ablation import command as baseline_command
from benchmarks.v5_deadline_reserve.contracts import run as interruption
from benchmarks.v5_deadline_reserve.study import read, write_gz

SIDES = ('white','black')


def command(p, role, seed, log, rounds=0, enabled=True):
    cmd = baseline_command(p,role,seed,log,rounds)
    if role == 'candidate':
        return ['/usr/bin/env', f'FOGITOS_LAST_REPLY_WEIGHTS={int(enabled)}', *cmd]
    return cmd


def qualify(p,out):
    parent=(ROOT/p['reserveBrain']).parent
    model=ROOT/p['modelDirectory']
    assert read(model/'summary.json')['playingPrototypeAuthorized']
    sources=out/'sources'
    sources.mkdir()
    for name,digest in read(parent/'build.json')['sources'].items():
        assert shared.sha(parent/'sources'/name)==digest
        shutil.copyfile(parent/'sources'/name,sources/name)
    adapt(sources,model)
    shutil.copyfile(HERE/'contracts.cpp',sources/'reply_contracts.cpp')
    for source,binary in [('reply_contracts.cpp','reply-contracts'),('brain.cpp','brain')]:
        subprocess.run(['c++','-std=c++17','-O3','-pthread',sources/source,'-o',out/binary],check=True)
    subprocess.run([out/'reply-contracts'],check=True)
    parity={}
    for role in ('reserve','candidate'):
        log=out/(role+'.jsonl')
        game=referee.run_match(command(p,role,p['safetySeed'],log,4,False),
            [sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed','483'],max_plies=10)
        assert not game.get('failedSide')
        rows=list(map(json.loads,log.read_text().splitlines()))
        assert len(rows)>=3 and not any(r.get('replyApplied') for r in rows)
        parity[role]=[{k:r[k] for k in ('move','positions','strategy','rootWorlds','iterations','expansions')} for r in rows]
    assert parity['candidate']==parity['reserve']
    shared.save(out/'build.json',dict(binary=shared.sha(out/'brain'), parent=shared.sha(parent/'brain'),
        parity=parity['reserve'], sources={f.name:shared.sha(f) for f in sources.iterdir()},
        interrupted=interruption(out/'brain',ROOT/p['stockfish'])))


def play(p,dest):
    spec=read(dest/'spec.json')
    seat=SIDES.index(spec['color'])
    roles=[spec['opponent']]*2
    roles[seat]='candidate'
    commands=[command(p,role,spec['seed']+(i!=seat)*1000000,dest/(SIDES[i]+'.jsonl')) for i,role in enumerate(roles)]
    shared.save(dest/'receipt.json',dict(roles=roles,commands=commands,clock=[180,2]))
    events=[]
    wrapper=shared.limited_bot(shared.isolated_bot(referee.Bot,events),ROOT/p['output']/'slots',6,dest/'startup.jsonl')
    limit=12 if spec['stage']=='safety' else 10000
    with patch.object(referee,'Bot',wrapper):
        game=referee.run_match(*commands,match_id=spec['id'],white_name=roles[0],black_name=roles[1],max_plies=limit)
    write_gz(dest/'replay.json.gz',game)
    write_gz(dest/'isolation.json.gz',events)
    assert 'startup' not in game['reason'].lower()
    audit_frames(game,limit)
    measured={}
    for i,side in enumerate(SIDES):
        path=dest/(side+'.jsonl')
        rows=list(map(json.loads,path.read_text().splitlines())) if path.exists() else []
        actual=[f['move'] for f in game['frames'][1+i::2]]
        common=min(len(rows),len(actual))
        assert len(actual)-1<=len(rows)<=len(actual)+int(game.get('failedSide')==side)
        assert [r['move'] for r in rows[:common]]==actual[:common]
        active=[r for r in rows if r.get('replyApplied')]
        assert all(i==seat and r['decisionSource']=='search' and 0<r['replyParents']<=8192 and
                   r['replyAttempted'] and not r['replyExpired'] and 0<r['replyVariation']<=1 and
                   1<r['freshWorlds']<=r['positions']<=32768 and r['overflowUpdates']==0 for r in active)
        if i==seat:
            measured=dict(attempted=sum(bool(r.get('replyAttempted')) for r in rows), applied=len(active),
                expired=sum(bool(r.get('replyExpired')) for r in rows),policies=dict(Counter(r['decisionSource'] for r in rows)))
        if path.exists():shared.compress(path)
    result=game['result']
    points=.5 if result=='1/2-1/2' else float((result=='1-0')==(seat==0))
    shared.save(dest/'score.json',dict(**spec,**measured,ok=True,points=points,result=result,reason=game['reason'],failedSide=game.get('failedSide')))


def run(path):
    p=read(path)
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    for name,digest in (p['hashes']|p['remoteHashes']).items():
        assert shared.sha(ROOT/name)==digest,name
    qualify(p,out)
    allocation=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=allocation['lanes']
    shared.save(out/'allocation.json',allocation)
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()

    def one(spec,lane):
        dest=out/spec['stage']/spec['id']
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/'spec.json',spec)
        result=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--game',dest],dest/'worker',lane,timeout=1800)
        if result['returncode']:raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1300:])
        return read(dest/'score.json')

    def publish(row):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(row),file=f)
        print(row.get('id',row.get('spec')),row.get('points'),row.get('error',''),flush=True)

    for stage in ('safety','match'):
        first,count=(p['safetySeed'],1) if stage=='safety' else (p['firstSeed'],p['pairs'])
        specs=[dict(stage=stage,id=f'{op}-{s}-{color}',seed=s,color=color,opponent=op)
               for op in ('reserve','frozen') for s in range(first,first+count) for color in SIDES]
        Random(first).shuffle(specs)
        rows=shared.schedule(specs,allocation['lanes'],one,publish)
        assert len(rows)==len(specs) and all(r['ok'] for r in rows)
        if stage=='safety':assert all(not r['failedSide'] for r in rows) and sum(r['applied'] for r in rows)>0
    summary={}
    for op in ('reserve','frozen'):
        panel=[r for r in rows if r['opponent']==op]
        assert len({(r['seed'],r['color']) for r in panel})==50
        summary[op]=dict(**shared.stats(panel),wdl=[sum(r['points']==x for r in panel) for x in (1,.5,0)],
            applied=sum(r['applied'] for r in panel),appliedGames=sum(r['applied']>0 for r in panel),
            expired=sum(r['expired'] for r in panel), ownForfeits=sum(r['failedSide']==r['color'] for r in panel),
            onBoardPoints=sum(r['points'] for r in panel if not r['failedSide']),onBoardGames=sum(not r['failedSide'] for r in panel))
    summary['advance']=(summary['frozen']['points']>=30 and summary['reserve']['points']>=28
        and summary['reserve']['paired95'][0]>.5 and all(
            r['ownForfeits']==0 and r['appliedGames']>=25 and r['onBoardPoints']>r['onBoardGames']/2 for r in summary.values()))
    shared.save(out/'summary.json',summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('--game',type=Path)
    args=parser.parse_args()
    if args.game:play(read(args.plan),args.game)
    else:run(args.plan.resolve())
