"""Terminal interventions for exchange proposals with matched v5 and RC4 continuations."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from referee import Bot, FowBoard, observation, fow_moves
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.correction_returns import branch
from benchmarks.material_exchange import study as harness
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read,save,sha


def is_wide(row):
    return bool((row.get('memoryGrowth') or {}).get('enabled'))


def qualify(p,folder,slots):
    board=FowBoard()
    view=observation(board,True)
    for label,package in p['defenders'].items():
        target=folder/label
        target.mkdir()
        seed=p['seedBase']-10
        cmd=[str(ROOT/p['nativePython']),'-I','-S','-B',str(ROOT/package/'launch.py'),
             '--seed',str(seed),'--metrics',str(target/'wire.jsonl')]
        bot=Bot(cmd,True,180.,2.)
        try:
            bot.observe(view,0)
            first,_=bot.move(180.)
        finally:
            bot.close()
        official=json.loads((target/'wire.jsonl').read_text().splitlines()[-1])
        actor=Actor(dict(python=p['nativePython'],payload=package),'white',seed,target/'rpc',slots)
        try:
            state=actor.call(dict(op='restore',ownMoves={},observations=[view],seconds=120.),125.)
            response=actor.call(dict(op='play',clock=180.,increment=2.,iterations=None),9.)
            assert state['complete'] and response['legal']==sorted(m.uci() for m in fow_moves(board))
            assert first==response['move'] and is_wide(official)==is_wide(response['row'])==(label=='rc4')
            assert all(official[k]==response['row'][k] for k in ['source','move','currentWorlds','roots','digest'])
            save(target/'parity.json',dict(move=first,seed=seed,package=package,wide=is_wide(official)))
        finally:
            actor.close()


def play(p,j,out):
    side=p['cases'][str(j['parent'])]['side']
    def actor(spec,seat,seed,path,slots):
        label='release' if seat==side else j['opponent']
        return Actor(dict(spec,payload=p['defenders'][label]),seat,seed,path,slots)
    with patch.object(branch,'Actor',actor):
        result=branch.run(p,p['cases'][str(j['parent'])],dict(j,opponent='release'),out)
    result['job']=j
    save(out/'result.json',result)


def audit(p,folder):
    rewards={}; receipts={}; sources=Counter(); plies=0
    for j in p['jobs']:
        c=p['cases'][str(j['parent'])]
        f=folder/f"branch-{j['index']:04d}"
        rec=read(f/'result.json')
        assert rec['status']=='complete' and rec['job']==j and rec['plies']>0
        sources.update(wire_check(p,folder,j));plies+=rec['plies']
        for side in ('white','black'):
            cmd=read(f/side/'command.json')
            op='release' if side==c['side'] else j['opponent']
            assert cmd[cmd.index('--payload')+1].endswith('/'+p['defenders'][op])
            for req,res in viewrpc(f/side):
                if req.get('op')=='play':
                    row=res['row']
                    assert is_wide(row)==(op=='rc4')
                    assert not row['error'] and row['uci']['restarts']==row['uci']['hardKills']==0
        key=(j['parent'],j['opponent'],j['repeat'])
        condition=(j['seed'],rec['receipt'])
        assert receipts.setdefault(key,condition)==condition
        idx=(*key,j['action'])
        assert idx not in rewards
        rewards[idx]=.5 if rec['result']=='1/2-1/2' else float((rec['result']=='1-0')==(c['side']=='white'))
    assert plies==sources.total() and len(rewards)==256
    groups=defaultdict(lambda:[0.,0.])
    rows=[]
    for c in p['cases'].values():
        scores={}
        for o in p['opponents']:
            by_move=[sum(rewards[c['index'],o,r,a] for r in range(p['repeats'])) for a in (0,1)]
            scores[o]=by_move
            for a,v in enumerate(by_move):groups[o][a]+=v
        rows.append(dict(origin=c['originSeed'],actions=c['actions'],ply=c['ply'],points=scores,
                         delta=sum(v[1]-v[0] for v in scores.values())/(2*p['repeats'])))
    assert len({r['origin'] for r in rows})==len(rows)==32
    rng=random.Random(p['seedBase']+93)
    delta=[r['delta'] for r in rows]
    draws=sorted(sum(rng.choices(delta,k=32))/32 for _ in range(20000))
    limits=[draws[499],draws[19499]]
    return dict(games=len(rewards),cleanExits=2*len(rewards),plies=plies,sources=sources,points=groups,
                possiblePerOpponent=len(rows)*p['repeats'],pairedGain=sum(delta)/len(rows),paired95=limits,
                passed=limits[0]>0 and all(b>=a for a,b in groups.values()),families=rows)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--index',type=int)
    ap.add_argument('--verify',action='store_true')
    a=ap.parse_args();p=read(a.plan);out=ROOT/p['output']
    if a.index is not None:
        play(p,p['jobs'][a.index],out/f'branch-{a.index:04d}')
    elif a.verify:
        with compute_slot('independent paired exchange wire audit'):
            assert read(out/'protocol.json')==p
            result=audit(p,out)
            assert result==read(out/'review.json')
            print(json.dumps({k:v for k,v in result.items() if k!='families'}))
    else:
        with patch.object(harness,'qualify',qualify), patch.object(harness,'audit',audit):
            harness.run(p,a.plan.resolve())
