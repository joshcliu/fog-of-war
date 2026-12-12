"""Closed replay, matched semantics, private-interface and counterfactual score audit."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from benchmarks.belief_value.data import read,save,sha
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.continuation import PrivateOpponent,digest,restore
from benchmarks.opponent_portfolio.policy import line
from benchmarks.opponent_portfolio.study import compare
from referee import fow_moves,observation,outcome,position_key


def audit_estimates(c,e):
    import random
    rng=random.Random(c['rootSeed'])
    worlds=rng.sample(sorted(set(c['roots'])),8)
    assert e['roots']==worlds
    for mode,f in e['arms'].items():
        count=f['pairedRoots']
        assert count%2==0 and count==len(f['lines']) and count<=8 and f['seconds']>=0
        if count<8:
            assert f['seconds']>=.15
        gap=0.
        for i,values in enumerate(f['lines']):
            style='pressure' if mode=='pressure' or (mode=='portfolio' and i%2) else 'capture'
            actual=[list(line(worlds[i],a,style)) for a in c['actions']]
            assert actual==values
            gap+=values[1][0]-values[0][0]
        avg=gap/count if count else 0.
        assert abs(avg-f['gap'])<1e-12 and f['choice']==int(count>=4 and avg>=.03)


def viewrpc(folder):
    with (folder/'private-rpc.jsonl').open() as fh:
        records=[json.loads(l) for l in fh]
    ins=[r['value'] for r in records if r['direction']=='input']
    outs=[r['value'] for r in records if r['direction']=='output']
    assert len(ins)==len(outs)
    return iter(zip(ins,outs))


def review(path,receipt):
    p=read(path/'protocol.json')
    assert p==read(ROOT/'benchmarks/plans'/(p['id']+'.json'))
    for filename,h in {**p['hashes'],**p['remoteHashes']}.items():
        assert sha(ROOT/filename)==h
    estimates=read(path/'estimates.json')
    for c,e in zip(p['cases'],estimates,strict=True):
        audit_estimates(c,e)
    rows=read(path/'rows.json')
    checked=0
    for job,row in zip(p['branches'],rows,strict=True):
        assert job==row['job']
        c=p['cases'][job['case']]
        folder=path/f"branch-{job['index']:03d}"
        if row['status']=='failed':
            assert read(folder/'failure.json')['error']==row['error']
            continue
        assert sha(folder/'game.json')==row['hash']
        g=read(folder/'game.json')
        assert g['job']==job and row['receipt']==g['receipt'] and g['status']==row['status'] and read(folder/'partial.json')==g['log']
        b,reps,clocks,records=restore(p,c)
        own=b.turn
        other=None
        channels={}
        for seat in (True,False):
            name='white' if seat else 'black'
            pre=records[name]
            if seat==own or job['opponent']=='release':
                ch=viewrpc(folder/name)
                first,ready=next(ch)
                assert first=={'side':name} and ready['ready']
                req,rep=next(ch)
                assert req==dict(op='restore',seconds=120.,**pre) and rep['complete']
                assert rep['ply']==rep['endpoint']==c['ply'] and rep['observation']==pre['observations'][-1]
                assert g['receipt'][name]==dict(history=digest(pre),updates=digest(rep['updates']),worlds=rep['worlds'])
                channels[seat]=ch
            else:
                other=PrivateOpponent(job['opponent'],seat,job['seed']+int(not seat))
                for n,view in enumerate(pre['observations']):
                    other.observe(view)
                    if str(n) in pre['ownMoves']:
                        other.record(chess.Move.from_uci(pre['ownMoves'][str(n)]))
        for n,m in enumerate(g['log']):
            assert outcome(b,reps) is None
            if n:
                for seat,ch in channels.items():
                    req,rep=next(ch)
                    assert req==dict(op='observe',observation=observation(b,seat)) and rep['queued']>0
                if other:
                    other.observe(observation(b,not own))
            seat=b.turn
            i=int(not seat)
            uci=m['move']
            if not n:
                req,rep=next(channels[seat])
                assert req==dict(op='force',move=uci) and rep['forced']==uci==c['actions'][job['action']]
                assert m['elapsed']==c['rootSeconds']
            elif seat in channels:
                req,rep=next(channels[seat])
                assert req==dict(op='play',clock=clocks[i],increment=2.,iterations=None)
                assert rep['observation']==observation(b,seat) and rep['move']==uci and rep['row']['source']==m['source']
            else:
                assert uci==other.choose()[0]
                other.record(chess.Move.from_uci(uci))
            assert 0<=m['elapsed']<clocks[i] and chess.Move.from_uci(uci) in fow_moves(b)
            clocks[i]+=2.-m['elapsed']
            b.push_uci(uci)
            reps[position_key(b)]+=1
        for seat,ch in channels.items():
            req,rep=next(ch)
            assert req==dict(op='close') and rep['closed'] and next(ch,None) is None
            assert read(folder/('white' if seat else 'black')/'exit.json')['returncode']==0
        if g['status']=='complete':
            assert clocks==g['clocks'] and outcome(b,reps)==(row['result'],g['reason'])
            checked+=1
        elif g['status']=='empty restored belief':
            assert not g['log'] and any(not x['worlds'] for x in g['receipt'].values())
        else:
            assert g['status']=='censored' and len(g['log'])==p['maxSuffixPlies'] and outcome(b,reps) is None
    comparison=compare(p,estimates,rows)
    assert comparison==read(path/'comparison.json')
    save(receipt,dict(verifiedBranches=checked,verifiedEstimates=len(estimates),protocol=sha(path/'protocol.json'),
                      estimates=sha(path/'estimates.json'),qualified=comparison['qualified']))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('archive',type=Path)
    ap.add_argument('receipt',type=Path)
    a=ap.parse_args()
    with compute_slot('opponent-portfolio-closed-review'):
        review(a.archive,a.receipt)
