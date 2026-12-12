"""Compare observed-move and private-state models of eventual wins, draws and losses."""
from collections import Counter, defaultdict, deque
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'vendor/mit-starter'))
import referee

chess = referee.chess
VALUES = dict(p=1,n=3,b=3,r=5,q=9,k=0)
N_STATE = 10
GAME_REASONS = {'King capturable','Threefold repetition','No legal moves','50-move rule','Move limit reached'}


class PrivateHistory:
    def __init__(self, white):
        self.white = white
        self.history = deque(maxlen=4)
        self.turn = 0
        self.captured = 0
        self.quiet = 0

    def decision(self, view, action):
        self.turn += 1
        a, b = chess.parse_square(action[:2]), chess.parse_square(action[2:4])
        piece, target = view[a],view[b]
        if not piece.isalpha() or piece.isupper()!=self.white or target=='?':
            raise ValueError(('move not present in private view',view,action))
        pawn = piece.lower()=='p'
        capture = target.isalpha() or (pawn and a%8!=b%8)
        taken = VALUES.get(target.lower(),int(capture))
        promoted = len(action)==5
        result=None
        if self.turn>=20 and self.turn%5==0:
            own=Counter(c.lower() for c in view if c.isalpha() and c.isupper()==self.white)
            other=Counter(c.lower() for c in view if c.isalpha() and c.isupper()!=self.white)
            material=sum(VALUES[k]*v for k,v in own.items())
            state=[min(100,self.turn),material-(39-self.captured),material,own['p'],other['p'],
                   sum(VALUES[k]*other[k] for k in 'nbrq'),(64-view.count('?'))/64.,int(other['k']>0),
                   min(8,self.quiet),int(any(old==view for old,_ in self.history))]
            previous=self.history[-1][1] if self.history else ''
            reverse=(len(previous)==len(action)==4 and previous==action[2:]+action[:2])
            progress=(b//8-a//8)*(1 if self.white else -1)
            result=state+[pawn,capture,promoted,piece.lower()=='k',reverse,(view,action) in self.history,taken,progress]
        self.history.append((view,action))
        self.captured+=taken
        self.quiet=0 if pawn or capture else self.quiet+1
        return result


def examples(game, colors):
    histories={s:PrivateHistory(s=='white') for s in colors}
    board=referee.FowBoard()
    frames=game['frames']
    extracted=[]
    for i,frame in enumerate(frames[:-1]):
        side=('white','black')[i%2]
        after=frames[i+1]
        move=chess.Move.from_uci(after['move'])
        if side in histories:
            features=histories[side].decision(frame[side],after['move'])
            if features is not None:
                if move not in referee.fow_moves(board) or frame['white']!=referee.observation(board,True) or frame['black']!=referee.observation(board,False):
                    raise ValueError(('course referee disagreement',game['id'],i))
                own_win='1-0' if side=='white' else '0-1'
                label=0 if game['result']==own_win else 1 if game['result']=='1/2-1/2' else 2
                extracted.append((features,label))
        board.push(move)
    return extracted


def opening(g):
    return tuple(f['move'] for f in g['frames'][1:9])


def public_group(g):
    teams=sorted(g['players'][s]['name'] for s in ('white','black'))
    unit='/'.join(teams)
    if 'Fogitos' in teams or g['reason'] not in GAME_REASONS:return 'unused',unit
    if 'Greek Gift' in teams:return 'Greek Gift',unit
    code=int.from_bytes(hashlib.sha256(unit.encode()).digest(),'big')
    return ('public validation' if code%5==0 else 'train'),unit


def collect(public, archives):
    seen=set()
    train_open=set()
    with gzip.open(public,'rt') as stream:
        for line in stream:
            g=json.loads(line)
            if public_group(g)[0]=='train':train_open.add(opening(g))
    rows=[]
    excludes=defaultdict(Counter)
    def add(g,part,unit,colors,ident):
        if ident in seen:raise ValueError(('duplicate',ident))
        seen.add(ident)
        if part=='unused' or g['reason'] not in GAME_REASONS:
            excludes[part]['outside population']+=1;return
        if part!='train' and opening(g) in train_open:
            excludes[part]['training opening']+=1;return
        items=examples(g,colors)
        if not items:excludes[part]['ended before landmark']+=1
        for x,y in items:rows.append((x,y,1./len(items),part,unit,ident))
    with gzip.open(public,'rt') as stream:
        for line in stream:
            g=json.loads(line);part,unit=public_group(g)
            add(g,part,unit,('white','black'),'public/'+g['id'])
    for path in archives:
        with tarfile.open(path) as arc:
            for m in arc:
                p=Path(m.name)
                if not m.isfile() or not p.name.endswith('.json.gz'):continue
                arm,pair,color=p.name.split('.')[0].split('-')
                if arm not in ('A3','rc12'):continue
                version='v10' if len(p.parts)==1 else p.parts[0].rsplit('-',1)[1]
                part=arm+'-'+version
                if version not in ('v10','v9','v8'):raise ValueError(m.name)
                game=json.loads(gzip.decompress(arc.extractfile(m).read()))
                if game[color]!=arm:raise ValueError(('wrong seat',m.name))
                add(game,part,part+'/'+pair,(color,),part+'/'+p.name)
    return rows,excludes


def probabilities(x,beta):
    logits=np.column_stack((x@beta,np.zeros(len(x))))
    e=np.exp(logits-logits.max(axis=1,keepdims=True))
    return e/e.sum(axis=1,keepdims=True)


def fit(x,y,w):
    n=x.shape[1]
    beta=np.zeros((n,2))
    penalty=np.ones(n);penalty[0]=0.
    target=np.eye(3)[y,:2]
    for _ in range(80):
        scores=probabilities(x,beta)[:,:2]
        grad=x.T@(w[:,None]*(scores-target))+penalty[:,None]*beta
        blocks=[[x.T@((w*scores[:,i]*((i==j)-scores[:,j]))[:,None]*x)
                 + (np.diag(penalty) if i==j else 0.) for j in range(2)] for i in range(2)]
        step=np.linalg.solve(np.block(blocks),grad.ravel(order='F')).reshape((n,2),order='F')
        beta-=step
        if np.max(np.abs(step))<1e-8:return beta
    raise ValueError('Newton fit failed')


def evaluate(rows):
    x,y,w,panel,unit,game=zip(*rows)
    x=np.asarray(x,float);y=np.array(y);w=np.array(w);panel=np.array(panel);unit=np.array(unit);game=np.array(game)
    train=panel=='train'
    mean=np.average(x[train],axis=0,weights=w[train])
    sd=np.sqrt(np.average((x[train]-mean)**2,axis=0,weights=w[train]));sd[sd==0]=1.
    x=np.column_stack((np.ones(len(x)),(x-mean)/sd))
    preds={};weights={}
    for name,n in [('state',N_STATE+1),('action',x.shape[1])]:
        beta=fit(x[train,:n],y[train],w[train]);weights[name]=beta.tolist()
        preds[name]=probabilities(x[:,:n],beta)
    out={}
    for name in sorted(set(panel)):
        mask=panel==name
        q0,q1=preds['state'][mask],preds['action'][mask]
        labels=y[mask]; ww=w[mask]
        idx=np.arange(len(labels))
        losses=np.column_stack([-np.log(q[idx,labels].clip(1.e-12)) for q in [q0,q1]])
        unique,ii=np.unique(unit[mask],return_inverse=True)
        g=np.bincount(ii,weights=ww*(losses[:,0]-losses[:,1]))
        size=np.bincount(ii,weights=ww)
        r=np.random.default_rng(861331).integers(len(unique),size=(10000,len(unique)))
        ci=np.quantile(g[r].sum(axis=1)/size[r].sum(axis=1),[.025,.975])
        out[name]=dict(games=len(set(game[mask])),positions=len(labels),units=len(unique),
                       drawGames=len(set(game[mask][labels==1])),weightedClassMix=np.bincount(labels,weights=ww,minlength=3).tolist(),
                       logLoss=np.average(losses,axis=0,weights=ww).tolist(),improvement95=ci.tolist(),
                       winBrier=[float(np.average((q[:,0]-(labels==0))**2,weights=ww)) for q in (q0,q1)],
                       drawBrier=[float(np.average((q[:,1]-(labels==1))**2,weights=ww)) for q in (q0,q1)])
    key=out['A3-v10']; base,challenger=key['logLoss']
    others=['A3-v9','A3-v8','rc12-v10','public validation','Greek Gift']
    gate=(out['train']['games']>=200 and out['train']['drawGames']>=30 and
          all(out[k]['games']>=20 for k in others+['A3-v10']) and
          key['improvement95'][0]>0 and challenger<=.99*base and
          all(key[k][1]<key[k][0] for k in ['winBrier','drawBrier']) and
          all(out[k]['logLoss'][1]<out[k]['logLoss'][0] for k in others))
    return dict(passed=bool(gate),panels=out,standardization=dict(mean=mean.tolist(),sd=sd.tolist()),coefficients=weights)


if __name__=='__main__':
    dest,public,*archives=map(Path,sys.argv[1:])
    inputs=[public,*archives,Path(__file__),Path(__file__).with_name('protocol.json')]
    rows,excluded=collect(public,archives)
    result=evaluate(rows)
    result.update(exclusions=excluded,inputSHA256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs})
    with dest.open('x') as out:json.dump(result,out,indent=2,allow_nan=False)
    print('Qualified:',result['passed'])
    for p,d in result['panels'].items():print(p,d['games'],d['logLoss'],d['improvement95'])
