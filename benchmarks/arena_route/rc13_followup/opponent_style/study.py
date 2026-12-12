"""Recognize opponent style from ten replies as seen by the focal player."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from memory_groups import inventory

PIECES = 'pnbrqk'
VALUE = dict(p=1, n=3, b=3, r=5, q=9, k=0)
OPPONENTS = ('v10','v9','v8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def square(s):
    return ord(s[0])-97+8*(int(s[1])-1)


def private_features(turns, white):
    """Input contains only the actor's three private views and own UCI per turn."""
    own = [Counter(),Counter()]
    style = [Counter(),Counter()]
    for n,(before, action, after, reply) in enumerate(turns):
        if any(len(view) != 64 or set(view) - set('pnbrqkPNBRQK?-') for view in (before, after, reply)):
            raise ValueError('Invalid private observation')
        phase = n//5
        a,b = square(action[:2]), square(action[2:4])
        man = before[a].lower()
        if before[a].isupper() != white or man not in PIECES:
            raise ValueError('Own record mismatch')
        orient = (lambda sq:sq) if white else (lambda sq:sq ^ 56)
        x,y=orient(a),orient(b)
        me,obs=own[phase],style[phase]
        me['piece/'+man]+=1
        me['from/'+str(x)]+=1
        me['to/'+str(y)]+=1
        me['forward ranks']+=y//8-x//8
        me['castle']+=man=='k' and abs(a-b)==2
        obs['our capture']+=before[b].isalpha() or (man=='p' and a%8!=b%8)
        changed=0
        for sq,(v,w) in enumerate(zip(after,reply)):
            r=orient(sq)//8; file=sq%8
            enemy=lambda c: c.isalpha() and c.isupper()!=white
            if enemy(w):
                t=w.lower()
                obs['seen/'+t]+=1
                obs['rank sum/'+t]+=r
                obs['center/'+t]+=int(r in (3,4) and file in (3,4))
            if v!='?' and w!='?' and v!=w:
                changed+=1
                if enemy(v):obs['depart/'+v.lower()]+=1
                if enemy(w):obs['arrive/'+w.lower()]+=1
                if v.isalpha() and not enemy(v):
                    obs['own piece lost']+=1
                    obs['own material lost']+=VALUE[v.lower()]
            obs['visibility changed']+=int((v=='?')!=(w=='?'))
            obs['squares seen']+=int(w!='?')
        obs['no shared-square change']+=changed==0
        obs['changed squares']+=changed
    def names(which):
        return {f'{i}/{k}':float(v) for i,values in enumerate(which) for k,v in values.items()}
    own_feats=names(own)
    return own_feats, {**own_feats,**names(style)}


def load(archives):
    splits, _ = inventory(archives[-1],amended=True)
    result=[];ids=set();families=defaultdict(set)
    for path in archives:
        with tarfile.open(path) as t:
            for m in t:
                if not m.isfile() or not m.name.endswith('.json.gz'):continue
                parts=Path(m.name).parts
                src=parts[0] if len(parts)>1 else 'attack-confirm-v10'
                opp=src.rsplit('-',1)[-1]
                if opp not in OPPONENTS:raise ValueError(src)
                cohort=src.split('-')[0]
                if cohort not in ('attack','v11rc7','v11rc1','v11rc2'):raise ValueError(src)
                panel={'attack':'A3','v11rc7':'RC7'}.get(cohort,splits.get(m.name))
                if panel=='unused':continue
                if panel not in ('A3','RC7','train','validation'):raise ValueError((src,panel))
                slot=parts[-1].split('.')[0]; _,pair,color=slot.split('-')
                ident=(src,slot)
                if ident in ids:raise ValueError(ident)
                ids.add(ident)
                frames=json.loads(gzip.decompress(t.extractfile(m).read()))['frames']
                family=' '.join(f['move'] for f in frames[1:9])
                families[panel].add(family)
                side=int(color=='black'); turns=[]
                if len(frames)-1>20+side:
                    for ply in range(side,20+side,2):
                        before,after,reply=frames[ply:ply+3]
                        turns.append((before[color],after['move'],after[color],reply[color]))
                features=private_features(turns,color=='white') if turns else None
                result.append(dict(id=ident,panel=panel,opponent=opp,pair=int(pair),color=color,
                                   family=family,features=features))
    if families['train']&families['validation']:raise ValueError('Opening leakage across development splits')
    development=families['train']|families['validation']
    for r in result:r['novel']=r['family'] not in development
    return result


def weights(rows):
    freq=Counter(r['opponent'] for r in rows)
    if set(freq)!=set(OPPONENTS):raise ValueError(('Missing opponent',freq))
    return np.asarray([(.5 if r['opponent']=='v10' else .25)/freq[r['opponent']] for r in rows])


def sigmoid(z):
    return 1/(1+np.exp(-np.clip(z,-35,35)))


def train(rows, channel):
    rows=[r for r in rows if r['features'] is not None]
    names=sorted(set().union(*(r['features'][channel] for r in rows)))
    x=np.asarray([[r['features'][channel].get(k,0) for k in names] for r in rows])
    w=weights(rows); y=np.asarray([r['opponent']=='v10' for r in rows])
    mean=w@x
    scale=np.sqrt(w@((x-mean)**2));scale[scale<1e-8]=1.
    x=np.column_stack((np.ones(len(x)), (x-mean)/scale))
    beta=np.zeros(x.shape[1]);penalty=np.diag([0.]+[.01]*len(names))
    for _ in range(50):
        prob=sigmoid(x@beta)
        hessian=x.T@((w*prob*(1-prob))[:,None]*x)+penalty
        step=np.linalg.solve(hessian,x.T@(w*(prob-y))+penalty@beta)
        beta-=step
        if np.max(np.abs(step))<1e-8:break
    else:raise ValueError('Fit did not converge')
    def predict(r):
        if not r['features']:return .5
        values=np.asarray([r['features'][channel].get(k,0.) for k in names])
        return float(sigmoid(beta[0]+(values-mean)/scale@beta[1:]))
    return predict,dict(names=names,mean=mean.tolist(),scale=scale.tolist(),coefficients=beta.tolist())


def hit(row, name):
    p=row[name]; label=row['opponent']=='v10'
    return .5 if p==.5 else float((p>.5)==label)


def summarize(rows, rng, intervals=False):
    if not rows:return {}
    arms={}
    for o in OPPONENTS:
        subset=[r for r in rows if r['opponent']==o];label=float(o=='v10')
        if not subset:raise ValueError('Missing group '+o)
        fam=defaultdict(list);pairs=defaultdict(list)
        for r in subset:
            fam[r['family']].append(hit(r,'full'))
            pairs[r['pair']].append([hit(r,'full'),hit(r,'full')-hit(r,'own')])
        arms[o]=dict(games=len(subset),abstentions=sum(r['features'] is None for r in subset),
                     families=len(fam),familyWeightedAccuracy=float(np.mean([np.mean(v) for v in fam.values()])),
                     recall={n:float(np.mean([hit(r,n) for r in subset])) for n in ('full','own')},
                     brier={n:float(np.mean([(r[n]-label)**2 for r in subset])) for n in ('full','own')},
                     v10ProbabilityQuantiles=np.quantile([r['full'] for r in subset],[.1,.5,.9]).tolist(),
                     bySeat={c:float(np.mean([hit(r,'full') for r in subset if r['color']==c])) for c in ('white','black')})
        if intervals:
            totals=np.asarray([[*np.sum(v,axis=0),len(v)] for v in pairs.values()])
            sample=totals[rng.integers(len(totals),size=(5000,len(totals)))].sum(axis=1)
            if o=='v10':boot=np.zeros((5000,2))
            boot+=(.5 if o=='v10' else .25)*sample[:,:2]/sample[:,2,None]
    def avg(field,n):
        return sum((.5 if o=='v10' else .25)*arms[o][field][n] for o in OPPONENTS)
    out=dict(opponents=arms,accuracy={n:avg('recall',n) for n in ('full','own')},brier={n:avg('brier',n) for n in ('full','own')})
    if intervals:out['balanced95']=np.quantile(boot,[.025,.975],axis=0).T.tolist()
    return out


def main(archives):
    rows=load(archives)
    fit=[r for r in rows if r['panel']=='train']
    models={}; rng=np.random.default_rng(313711)
    for i,n in enumerate(('own','full')):
        predictor,models[n]=train(fit,i)
        for r in rows:r[n]=predictor(r)
    panels={}
    for name in ('validation','RC7','A3'):
        z=[r for r in rows if r['panel']==name]
        panels[name]=summarize(z,rng)
        if name!='validation':
            panels[name+'-novel']=summarize([r for r in z if r['novel']],rng,True)
    v=panels['A3-novel']
    ok=(all(z['games']>=20 and z['recall']['full']>=.6 for z in v['opponents'].values()) and v['accuracy']['full']>=.7
        and v['balanced95'][0][0]>.6 and v['accuracy']['full']-v['accuracy']['own']>=.07)
    return dict(advance=bool(ok),protocol=sha(Path(__file__).with_name('protocol.json')),inputs={p.name:sha(p) for p in archives},
                subsets=Counter(r['panel'] for r in rows),reports=panels,models=models,
                heldout=[{k:r[k] for k in ('id','opponent','panel','pair','color','novel','own','full')} for r in rows if r['panel'] in ('A3','RC7')])


if __name__=='__main__':
    print(json.dumps(main(list(map(Path,sys.argv[1:]))),allow_nan=False))
