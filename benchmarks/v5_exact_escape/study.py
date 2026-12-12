"""Can an exact one-reply certificate improve the RC1 checkpoint's game score?"""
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
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve.ablation import command as old_command
from benchmarks.v5_deadline_reserve.study import read, write_gz
from benchmarks.v5_deadline_reserve.contracts import run as interruption

SIDES=('white','black')
PATCH='''choice=uci(result.first);m=std::move(result.second);
                        if(!prefix){
                            const double scan_start=now();
                            auto guard=exact_escape(bot->belief,result.first,*bot->search->actual,
                                                    std::min(scan_start+.012,deadline-.005));
                            m.set("escapeTests",guard.examined);
                            m.flag("escapeWitness",guard.witnessed);
                            m.flag("escapeExpired",guard.expired);
                            m.flag("escapeSwitched",guard.certified);
                            m.set("escapeSeconds",now()-scan_start);
                            if(guard.certified){
                                m.text("escapeOriginal",choice);
                                m.set("escapeVerifiedWorlds",bot->belief.states.size());
                                choice=uci(guard.move);
                            }
                        }'''


def qualify(p,out):
    parent=(ROOT/p['reserveBrain']).parent
    src=out/'sources'
    src.mkdir()
    manifest=read(parent/'build.json')
    for name,digest in manifest['sources'].items():
        assert shared.sha(parent/'sources'/name)==digest
        shutil.copyfile(parent/'sources'/name,src/name)
    brain=src/'brain.cpp'
    source=brain.read_text()
    anchor='choice=uci(result.first);m=std::move(result.second);'
    assert source.count(anchor)==1
    brain.write_text(source.replace('#include "adaptive.hpp"','#include "adaptive.hpp"\n#include "escape.hpp"')
                     .replace(anchor,PATCH))
    for name in ('contracts.cpp','escape.hpp'):
        shutil.copyfile(HERE/name,src/('escape_contracts.cpp' if name=='contracts.cpp' else name))
    for cpp,binary in [('escape_contracts.cpp','escape-contracts'),('brain.cpp','brain')]:
        subprocess.run(['c++','-std=c++17','-O3','-pthread',src/cpp,'-o',out/binary],check=True)
    subprocess.run([out/'escape-contracts'],check=True)
    stale=interruption(out/'brain',ROOT/p['stockfish'])
    parity={}
    for role in ('reserve','candidate'):
        log=out/(role+'.jsonl')
        cmd=old_command(p,role,p['safetySeed'],log,rounds=4)
        g=referee.run_match(cmd,[sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed','483'],max_plies=10)
        assert not g.get('failedSide')
        rows=list(map(json.loads,log.read_text().splitlines()))
        assert len(rows)>=3 and not any(r.get('escapeSwitched') for r in rows)
        parity[role]=[{k:r[k] for k in ('move','positions','strategy','rootWorlds','iterations','expansions')} for r in rows]
    assert parity['reserve']==parity['candidate']
    shared.save(out/'build.json',dict(candidate=shared.sha(out/'brain'),parent=shared.sha(parent/'brain'),
                                     sources={f.name:shared.sha(f) for f in src.iterdir()},interruption=stale,parity=parity['reserve']))


def check_game(game,trace,side,limit):
    audit_frames(game,limit)
    seat=SIDES.index(side)
    steps=game['frames'][1+seat::2]
    n=min(len(steps),len(trace))
    assert len(steps)-1<=len(trace)<=len(steps)+int(game.get('failedSide')==side)
    assert [r['move'] for r in trace[:n]]==[f['move'] for f in steps[:n]]
    diagnostics=[]
    board=referee.FowBoard()
    for i,frame in enumerate(game['frames'][1:]):
        idx=i//2
        if i%2==seat and idx<n and trace[idx].get('escapeSwitched'):
            row=trace[idx]
            assert row['decisionSource']=='search' and row['escapeWitness'] and row['escapeVerifiedWorlds']==row['positions']>0
            assert row['overflowUpdates']==0 and not row['escapeExpired']
            assert row['escapeOriginal']!=row['move']
            # Only the independent postgame auditor examines the referee board.
            def loses(uci):
                board.push(board.parse_uci(uci))
                exposed=board.is_attacked_by(board.turn,board.king(not board.turn)) and board.king(board.turn) is not None
                board.pop()
                return exposed
            old_loses=loses(row['escapeOriginal'])
            assert not loses(row['move'])
            diagnostics.append(dict(ply=i+1,original=row['escapeOriginal'],chosen=row['move'],worlds=row['positions'],
                                    originalLostImmediately=old_loses,bank=row['bank']))
        board.push(board.parse_uci(frame['move']))
    return diagnostics


def play(p,dest):
    spec=read(dest/'spec.json')
    side=spec['color'];seat=SIDES.index(side);out=ROOT/p['output']
    roles=[spec['opponent']]*2
    roles[seat]='candidate'
    commands=[old_command(p,role,spec['seed']+(i!=seat)*1000000,dest/(SIDES[i]+'.jsonl'))
              for i,role in enumerate(roles)]
    shared.save(dest/'receipt.json',dict(roles=roles,commands=commands,clock=[180,2]))
    events=[]
    wrapper=shared.limited_bot(shared.isolated_bot(referee.Bot,events),out/'slots',6,dest/'startup.jsonl')
    limit=12 if spec['stage']=='safety' else 10000
    with patch.object(referee,'Bot',wrapper):
        g=referee.run_match(*commands,match_id=spec['id'],white_name=roles[0],black_name=roles[1],max_plies=limit)
    write_gz(dest/'replay.json.gz',g);write_gz(dest/'isolation.json.gz',events)
    assert 'startup' not in g['reason'].lower()
    path=dest/(side+'.jsonl')
    trace=list(map(json.loads,path.read_text().splitlines())) if path.exists() else []
    switches=check_game(g,trace,side,limit)
    for color in SIDES:
        path=dest/(color+'.jsonl')
        if path.exists():shared.compress(path)
    points=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(side=='white'))
    shared.save(dest/'score.json',dict(**spec,ok=True,points=points,result=g['result'],reason=g['reason'],
                failedSide=g.get('failedSide'),policies=dict(Counter(r['decisionSource'] for r in trace)),
                switches=switches,witnesses=sum(bool(r.get('escapeWitness')) for r in trace),
                abortedScans=sum(bool(r.get('escapeExpired')) for r in trace)))


def run(path):
    p=read(path);out=ROOT/p['output'];out.mkdir(exist_ok=False);shutil.copyfile(path,out/'protocol.json')
    for name,digest in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/name)==digest,name
    qualify(p,out)
    allocation=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=allocation['lanes'];shared.save(out/'allocation.json',allocation)
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()
    def play_one(spec,lane):
        dest=out/spec['stage']/spec['id'];dest.mkdir(parents=True);shared.save(dest/'spec.json',spec)
        result=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--game',dest],dest/'worker',lane,timeout=1800)
        if result['returncode']:raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1300:])
        return read(dest/'score.json')
    def publish(row):
        with (out/'completed.jsonl').open('a') as target:print(json.dumps(row),file=target)
        print(row.get('id',row.get('spec')),row.get('points'),row.get('error',''),flush=True)
    for stage in ('safety','match'):
        start,count=(p['safetySeed'],1) if stage=='safety' else (p['firstSeed'],p['pairs'])
        specs=[dict(id=f'{op}-{seed}-{color}',seed=seed,color=color,opponent=op,stage=stage)
               for op in ('reserve','frozen') for seed in range(start,start+count) for color in SIDES]
        random.Random(start).shuffle(specs)
        rows=shared.schedule(specs,allocation['lanes'],play_one,publish)
        assert len(rows)==len(specs) and all(r['ok'] for r in rows)
        if stage=='safety':assert all(r['failedSide'] is None for r in rows)
    summary={}
    for op in ('reserve','frozen'):
        panel=[r for r in rows if r['opponent']==op]
        summary[op]=dict(**shared.stats(panel),wdl=[sum(r['points']==x for r in panel) for x in (1,.5,0)],
                         switches=sum(len(r['switches']) for r in panel),
                         switchedGames=sum(bool(r['switches']) for r in panel),
                         originalWouldLose=sum(s['originalLostImmediately'] for r in panel for s in r['switches']))
    shared.save(out/'summary.json',summary)


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('plan',type=Path);ap.add_argument('--game',type=Path)
    a=ap.parse_args()
    if a.game:play(read(a.plan),a.game)
    else:run(a.plan.resolve())
