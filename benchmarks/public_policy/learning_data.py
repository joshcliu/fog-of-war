"""Strict private feature encoding and group/game/perspective/turn weighting."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SYMBOLS = 'PNBRQKpnbrqk'
PROMOTIONS = ' qrbn'
VALUES = {'-':0, '?':0, 'p':1, 'n':3, 'b':3, 'r':5, 'q':9, 'k':0}
ARMS = ('linear', 'current', 'memory')

def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, value):
    with Path(path).open('x') as f: json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
def identifier(row):
    m = row['metadata']; return f"{m['game']}:{m['side']}:{row['features']['ply']}"


def weights(rows):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for i,r in enumerate(rows):
        m=r['metadata'];groups[m['group']][m['game']][m['side']].append(i)
    w=np.zeros(len(rows),dtype=np.float64)
    for games in groups.values():
        for actors in games.values():
            for indices in actors.values():
                w[indices]=len(rows)/(len(groups)*len(games)*len(actors)*len(indices))
    assert np.isclose(w.sum(),len(rows))
    return w


def aggregate(rows, values):
    groups=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for r,v in zip(rows,values):
        m=r['metadata'];groups[m['group']][m['game']][m['side']].append(float(v))
    assert len(rows)==len(values)
    return {g:float(np.mean([np.mean([np.mean(v) for v in actors.values()])
                            for actors in games.values()])) for g,games in groups.items()}


def mean(rows, values): return float(np.mean(list(aggregate(rows,values).values())))


def encode(feature):
    assert set(feature)=={'side','view','previousView','memory','ages','rights','ep',
                          'lastOwnMove','clock','ply','legal'}
    white=feature['side']=='white';canon=lambda sq:sq if white else sq^56
    planes=np.zeros((34,64),dtype=np.float32)
    for sq,(visible,remembered) in enumerate(zip(feature['view'],feature['memory'])):
        at=canon(sq);visible=visible if white else visible.swapcase()
        remembered=remembered if white else remembered.swapcase()
        if visible in SYMBOLS: planes[SYMBOLS.index(visible),at]=1
        planes[12,at]=visible!='?'
        if remembered in SYMBOLS: planes[20+SYMBOLS.index(remembered),at]=1
        planes[32,at]=remembered!='?'
        planes[33,at]=np.log1p(min(128,feature['ages'][sq]))/np.log(129)
    rank=0 if white else 7
    planes[13,:]=bool(feature['rights'] & (1<<(rank*8)))
    planes[14,:]=bool(feature['rights'] & (1<<(rank*8+7)))
    if feature['ep'] is not None: planes[15,canon(feature['ep'])]=1
    def square(name): return ord(name[0])-97+8*(int(name[1])-1)
    if feature['lastOwnMove']:
        last=feature['lastOwnMove'];planes[16,canon(square(last[:2]))]=1;planes[17,canon(square(last[2:4]))]=1
    planes[18,:]=min(feature['clock'],600)/600;planes[19,:]=min(feature['ply'],256)/256
    actions=[];descriptors=[]
    for move in feature['legal']:
        origin,target=square(move[:2]),square(move[2:4]);a,b=canon(origin),canon(target)
        piece=feature['view'][origin].lower();captured=feature['view'][target].lower()
        promotion=move[4] if len(move)==5 else ' '
        actions.append((a,b,PROMOTIONS.index(promotion)))
        v=np.zeros(20,dtype=np.float32);v[0]=1;v[1+'pnbrqk'.index(piece)]=1
        v[7]=VALUES[captured]/9;v[8]=captured=='k';v[9]=VALUES.get(promotion,0)/9
        v[10]=piece=='k' and abs(a-b)==2
        v[11]=piece=='p' and target==feature['ep'] and a%8!=b%8
        v[12:16]=[a%8/7,a//8/7,b%8/7,b//8/7]
        v[16:18]=[abs(a%8-b%8)/7,abs(a//8-b//8)/7]
        v[18]=1-(abs(b%8-3.5)+abs(b//8-3.5))/7
        v[19]=captured not in '?-' or bool(v[11]);descriptors.append(v)
    assert actions and len(actions)==len(set(actions))
    return planes.reshape(34,8,8),np.array(actions,dtype=np.int64),np.array(descriptors,dtype=np.float32)


def arrays(rows):
    import torch
    n=max(len(r['features']['legal']) for r in rows);count=len(rows)
    features=np.empty((count,34,8,8),dtype=np.float32);actions=np.zeros((count,n,3),dtype=np.int64)
    descriptors=np.zeros((count,n,20),dtype=np.float32);mask=np.zeros((count,n),dtype=np.bool_)
    for i,row in enumerate(rows):
        f,a,d=encode(row['features']);size=len(a);features[i]=f;actions[i,:size]=a
        descriptors[i,:size]=d;mask[i,:size]=True
    return [torch.from_numpy(x) for x in (features,actions,descriptors,mask)]


def export(plan, output):
    review=read(ROOT/plan['foundationReview']);assert review['passed']
    split={s:[] for s in ('train','validation','test')};ids=set()
    for name,digest in sorted(review['exportHashes'].items()):
        assert sha(ROOT/name)==digest
        for line in (ROOT/name).read_text().splitlines():
            row=json.loads(line);key=identifier(row);assert key not in ids;ids.add(key)
            assert set(row)=={'metadata','features','target'} and row['target'] in row['features']['legal']
            split[row['metadata']['split']].append(row)
    groups={s:{r['metadata']['group'] for r in rows} for s,rows in split.items()}
    assert not groups['train']&groups['validation'] and not groups['train']&groups['test'] and not groups['validation']&groups['test']
    for name,rows in split.items():
        rows.sort(key=identifier);assert len(rows)==review['splitRows'][name]
        assert len(groups[name])==review['splitGroups'][name];save(output/(name+'.json'),rows)
    return dict(passed=True,rows={s:len(v) for s,v in split.items()},groups={s:len(v) for s,v in groups.items()},
                hashes={s:sha(output/(s+'.json')) for s in split})


def contracts():
    from copy import deepcopy
    view=list('?'*64)
    for sq,piece in ((0,'K'),(9,'P'),(18,'p'),(8,'-'),(17,'-')): view[sq]=piece
    f=dict(side='white',view=''.join(view),previousView=None,memory=''.join(view),ages=[7]*64,
           rights=128,ep=None,lastOwnMove='b1b2',clock=180.,ply=10,legal=['a1a2','b2b3','b2c3'])
    mirrored=deepcopy(f);mirrored['side']='black';mirrored['rights']=128<<56
    for field in ('view','memory'):mirrored[field]=''.join(f[field][sq^56].swapcase() for sq in range(64))
    mirrored['ages']=[f['ages'][sq^56] for sq in range(64)]
    def flip(move):return move[0]+str(9-int(move[1]))+move[2]+str(9-int(move[3]))+move[4:]
    mirrored['lastOwnMove']=flip(f['lastOwnMove']);mirrored['legal']=[flip(m) for m in f['legal']]
    assert all(np.array_equal(a,b) for a,b in zip(encode(f),encode(mirrored)))
    bad=dict(f,result='1-0')
    try:encode(bad)
    except AssertionError:pass
    else:raise AssertionError('Undeclared field accepted')
    rows=[]
    for group,game,side,n in [('a','one','white',1),('a','one','black',2),('a','two','white',3),('b','three','white',4)]:
        rows += [dict(metadata=dict(group=group,game=game,side=side)) for _ in range(n)]
    w=weights(rows)/len(rows)
    assert np.isclose(w[:6].sum(),.5) and np.isclose(w[6:].sum(),.5)
    values=np.arange(10,dtype=float);assert np.isclose((w*values).sum(),mean(rows,values))
    return dict(passed=True,colorCanonicalization=True,extraFieldsRejected=True,hierarchicalWeights=True)
