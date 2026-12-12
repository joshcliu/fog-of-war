"""Seal private pre-response forecasts, then independently reconstruct the replies for scoring."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import numpy as np
from referee import FowBoard,fow_moves,observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.check_choices import exposed_king,forecast
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player,private_view,move_features

DESIGN=ROOT/'benchmarks/exchange_choice/reply_forecast_design.json'


def init(model):
    global player
    player=Player(ROOT/model)


def predict(roots,name,ply):
    records=[];menu_cache={}
    move=chess.Move.from_uci(name)
    for fen,w in Counter(roots).items():
        b=FowBoard(fen);opp=not b.turn
        tracker=ObservationTracker(opp,rights=int(b.castling_rights & b.occupied_co[opp]))
        tracker.observe(observation(b,opp))
        b.push(move)
        if exposed_king(b):continue
        view=observation(b,opp);tracker.observe(view)
        moves=sorted(tracker.legal_moves(),key=lambda m:m.uci())
        assert set(moves)==set(fow_moves(b))
        captures=tuple(i for i,m in enumerate(moves) if m.promotion or b.is_capture(m))
        key=(view,tuple(moves),captures)
        if key not in menu_cache:
            tokens=private_view(view,opp)
            state=player.states(tokens,np.zeros_like(tokens),True,ply+1)[0]
            flips=0 if opp else 56
            fr=np.array([m.from_square^flips for m in moves])
            to=np.array([m.to_square^flips for m in moves])
            features=move_features(tokens,fr,to,np.array([(m.promotion or 1)-1 for m in moves]))
            logits=player.policy(state,features).astype(float)
            weights=np.exp(logits-logits.max())
            menu_cache[key]=(len(captures)/len(moves),sum(weights[i] for i in captures)/weights.sum())
        records.append((view,w,captures,menu_cache[key]))
    with_offer=sum(w for _,w,c,_ in records if c)
    if 4*with_offer<len(roots):return None
    live=sum(w for _,w,_,_ in records)
    _,greedy=forecast(roots,name)
    return dict(roots=len(roots),live=live,offerRoots=with_offer,
        uniform=sum(w*x[0] for _,w,_,x in records)/live,
        learned=sum(w*x[1] for _,w,_,x in records)/live,
        greedy=sum(w*bool(greedy[v]) for v,w,_,_ in records)/live)


def one(inp):
    job,path,actor=inp
    g=ROOT/path
    rows=[r for r in map(json.loads,(g/(actor+'.jsonl')).read_text().splitlines())
          if 16<=r['ply']<=64 and r['source']=='search' and not r['error'] and r['roots']]
    def rank(r):
        return sha256(f"{job}/{g.parent.name}/{actor}/{r['ply']}".encode()).digest()
    for r in sorted(rows,key=rank):
        prediction=predict(r['roots'],r['move'],r['ply'])
        if prediction:
            return dict(path=path,actor=actor,ply=r['ply'],move=r['move'],pred=prediction)
    return dict(path=path,actor=actor,pred=None)


def score(p,seals):
    data=[]
    for row in seals:
        if not row['pred']:continue
        g=ROOT/row['path']
        frames=read(g/'replay.json')['frames'];ply=row['ply']
        if ply+2>=len(frames):continue
        b=FowBoard()
        for f in frames[1:ply+2]:b.push_uci(f['move'])
        assert frames[ply+1]['move']==row['move']
        m=chess.Move.from_uci(frames[ply+2]['move']);assert m in fow_moves(b)
        label=int(bool(m.promotion or b.is_capture(m)))
        data.append(dict(game=g.parent.name,seed=read(g/'spec.json')['seed'],ply=ply,
                         defender='v5' if row['actor']=='candidate' else 'wide',label=label,**row['pred']))
    keys=('greedy','uniform','learned')
    losses=np.array([[(r[k]-r['label'])**2 for k in keys] for r in data])
    seeds=sorted({r['seed'] for r in data})
    sums=[];n=[]
    for seed in seeds:
        m=np.array([r['seed']==seed for r in data])
        sums.append(losses[m].sum(axis=0));n.append(m.sum())
    rng=np.random.default_rng(138529420)
    indices=rng.integers(0,len(seeds),size=(20000,len(seeds)))
    means=np.array(sums)[indices].sum(axis=1)/np.array(n)[indices].sum(axis=1)[:,None]
    intervals={k:np.quantile(means[:,i]-means[:,2],[.025,.975]).tolist() for i,k in enumerate(keys[:2])}
    by_type={}
    for who in ['v5','wide','all']:
        m=np.array([who=='all' or r['defender']==who for r in data])
        rows=[r for r,keep in zip(data,m) if keep]
        by_type[who]=dict(n=len(rows),actualCaptures=sum(r['label'] for r in rows),
            brier=dict(zip(keys,losses[m].mean(axis=0))),
            meanForecast={k:sum(r[k] for r in rows)/len(rows) for k in keys})
    ok=len(seeds)>=40 and all(by_type[t]['n']>=64 for t in ('v5','wide')) and all(v[0]>0 for v in intervals.values())
    ok=ok and all(by_type[t]['brier']['learned']<=by_type[t]['brier'][k] for t in ('v5','wide') for k in keys[:2])
    return dict(qualified=bool(ok),distinctFamilies=len(seeds),sealed=len(seals),found=sum(bool(r['pred']) for r in seals),
                scored=len(data),groups=by_type,paired95BrierImprovement=intervals,examples=data)


def main():
    p=read(DESIGN);out=ROOT/'results'/p['id'];out.mkdir()
    source=ROOT/p['source'];games=sorted(source.glob('wide/population-*/game'))
    assert len(games)==100
    tasks=[(p['id'],str(g.relative_to(ROOT)),a) for g in games for a in ('candidate','opponent')]
    pins={str(f.relative_to(ROOT)):sha(f) for f in [DESIGN,Path(__file__),ROOT/p['model'],
        ROOT/'research/full_menu_player.py',ROOT/'benchmarks/exchange_choice/check_choices.py',
        ROOT/'vendor/mit-starter/referee.py',ROOT/'vendor/mit-starter/uniform_random.py',
        *[g/f for g in games for f in ('spec.json','replay.json','candidate.jsonl','opponent.jsonl')]]}
    save(out/'pins.json',pins)
    with ProcessPoolExecutor(6,initializer=init,initargs=(p['model'],)) as pool:
        seals=list(pool.map(one,tasks))
    save(out/'forecasts.json',seals)
    result=score(p,read(out/'forecasts.json'))
    result['sealedHash']=sha(out/'forecasts.json')
    save(out/'review.json',result)
    print({k:v for k,v in result.items() if k!='examples'})

if __name__=='__main__':
    with compute_slot('grade transfer of the frozen full-menu reply policy'):main()
