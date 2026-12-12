"""Independent private-RPC and official-referee audit of archived evidence."""
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
from benchmarks.private_checkpoint.wire import decode as decode_belief

def text(path):
    path=Path(path)
    if path.exists():return path.read_text()
    with gzip.open(str(path)+'.gz','rt') as f:return f.read()
def read(path):return json.loads(text(path))
def sha(path):
    path=Path(path);h=hashlib.sha256()
    opener=open if path.exists() else gzip.open;source=path if path.exists() else Path(str(path)+'.gz')
    with opener(source,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def rng_digest(seed):
    def encode(v):return {'type':'tuple','items':[encode(x) for x in v]} if isinstance(v,tuple) else v
    return digest(encode(random.Random(seed).getstate()))
def configure(plan):
    sys.path[:0]=[str(ROOT/'vendor/mit-starter'),str(ROOT/plan['payload']/'runtime/site-packages')]
def pairs(folder):
    rows=[json.loads(s) for s in text(folder/'private-rpc.jsonl').splitlines()]
    assert len(rows)%2==0 and read(folder/'exit.json')['returncode']==0
    result=[]
    for i in range(0,len(rows),2):
        assert rows[i]['direction']=='input' and rows[i+1]['direction']=='output'
        q,v=rows[i]['value'],rows[i+1]['value']
        allowed={None:{'side'},'start':{'op','observation'},'observe':{'op','observation'},'restore':{'op','path'},
            'checkpoint':{'op','folder'},'branch':{'op','move','seed'},'play':{'op','iterations','seconds'},'close':{'op'}}
        assert set(q)==allowed[q.get('op')];result.append((q,v))
    assert result[-1]==(dict(op='close'),dict(closed=True));return result

def replay(frames):
    from referee import FowBoard,fow_moves,observation,position_key,outcome
    b=FowBoard();reps=Counter({position_key(b):1});legal={}
    assert frames[0]['ply']==0
    for frame in frames:
        ply=frame['ply'];assert ply==len(b.move_stack)+(1 if frame['move'] else 0)
        if frame['move']:
            assert outcome(b,reps) is None
            move=b.parse_uci(frame['move']);assert move in fow_moves(b)
            b.push(move);reps[position_key(b)]+=1
        assert frame['board']==''.join(b.piece_at(s).symbol() if b.piece_at(s) else '-' for s in range(64))
        assert frame['white']==observation(b,True) and frame['black']==observation(b,False)
        assert frame['clocks']==[180.,180.]
        legal[ply]=sorted(m.uci() for m in fow_moves(b))
    return outcome(b,reps),legal
def audit_rpc(folder,frames,legal,side,checkpoint=None,future_seed=None,forced=None):
    rows=pairs(folder);assert rows[0][0]==dict(side=side)
    by_ply={f['ply']:f for f in frames};ply=0 if checkpoint is None else checkpoint['state']['ply'];played=[]
    for q,v in rows[1:-1]:
        op=q['op']
        if op=='restore':
            assert checkpoint and v['state']==checkpoint['state']
            assert v['restoration']['stateSha256']==checkpoint['checkpoint']['sha256'] and v['restoration']['replay']['matched']
            assert q['path']==checkpoint['checkpoint']['path']
        elif op in ('start','observe'):
            if op=='observe':ply+=1
            assert q['observation']==by_ply[ply][side] and v['observation']==q['observation']
            assert v['ply']==v['endpoint']==ply and v['complete'] and v['own'] is None
            if (ply%2==0)==(side=='white'):assert v['legal']==legal[ply]
            else:assert v['legal'] is None
        elif op=='play':
            assert q==dict(op='play',iterations=128,seconds=20.) and (ply%2==0)==(side=='white')
            assert v['state']['legal']==legal[ply] and v['state']['observation']==by_ply[ply][side]
            assert v['move'] in legal[ply] and v['state']['own']==v['move']
            if ply+1 in by_ply:assert v['move']==by_ply[ply+1]['move']
            row=v['row'];assert row['source'] in ('search','book','emergency') and not row['error'] and not row['searchInterrupted']
            assert all(row['uci'][k]==0 for k in ('restarts','stops','drains','hardKills')) and not row['uci']['pending']
            assert row['decisionSeconds']<=20.15
            if row['source']=='search':
                f=v['fixed'];assert f['iterations']==128 and f['move']==v['move']
                assert set(f['policy'])<=set(legal[ply]) and abs(sum(f['policy'].values())-1)<1e-9
            elif row['source']=='emergency':assert row['currentWorlds']==0
            played.append((ply,v))
        elif op=='branch':
            assert checkpoint and future_seed is not None and q==dict(op='branch',seed=future_seed,move=forced)
            assert v['before']==checkpoint['state']
            assert all(v['before'][k]==v['after'][k] for k in v['before'] if k not in ('own','rngSha256'))
            assert v['after']['own']==forced
            assert v['after']['rngSha256']==rng_digest(future_seed)
            assert v['uci']==checkpoint['checkpoint']['uci']
        elif op=='checkpoint':
            assert v['state']['ply']==ply
        else:raise AssertionError(op)
    return played
