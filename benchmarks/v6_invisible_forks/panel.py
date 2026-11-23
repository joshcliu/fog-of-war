"""Private-history native root export and paired held-out coverage grading."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
import chess
from benchmarks.v6_simulated_belief.data import Sightings
from benchmarks.v6_invisible_forks.simulate import placement
from referee import FowBoard, observation


def number(text):
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8],'little')


def replies(board):
    side=board.turn
    result=set()
    for own in board.generate_pseudo_legal_moves():
        nxt=board.copy(stack=False)
        nxt.push(own)
        if nxt.king(not side) is None:
            continue
        kings=nxt.kings & nxt.occupied_co[side]
        for reply in nxt.generate_pseudo_legal_moves(to_mask=kings):
            result.add(own.uci()+'.'+reply.uci())
    return result


def inspect(args):
    game,plan,binary=args
    path=Path(game['path'])
    data=path.read_bytes()
    assert hashlib.sha256(data).hexdigest()==game['sha256']
    frames=json.loads(gzip.decompress(data))['frames']
    seat=game['side']; white=seat=='white'
    panels=defaultdict(list)
    for lo,hi in plan['windows']:
        eligible=[t for t in range(lo,min(len(frames)-1,hi+1)) if (t%2==0)==white]
        silent=[t for t in eligible if frames[t][seat]==frames[t-1][seat]]
        for label,ts in [('representative',eligible),('silent',silent)]:
            if ts:
                panels[min(ts,key=lambda t:number(game['sha256']+str(t)))].append(label)
    if not panels:
        return []
    memory=Sightings()
    true_board=FowBoard()
    lines=[]; examples={}
    for t in range(max(panels)+1):
        f=frames[t]; view=f[seat]
        assert observation(true_board,white)==view and f['ply']==t
        memory.observe(view,t,white)
        lines.append('view '+view)
        if true_board.turn==white:
            lines.append('turn '+str(f['clocks'][0 if white else 1]))
        if t in panels:
            salt=number('pool '+game['sha256']+str(t))
            lines.append(f'query {t} {salt}')
            examples[t]=dict(ply=t,x=memory.pack(t),truth=placement(true_board,white),
                replies=replies(true_board),legal={m.uci() for m in true_board.generate_pseudo_legal_moves()},
                panels=panels[t],seed=number('draw '+game['sha256']+str(t)))
        if t<max(panels):
            action=frames[t+1]['move']
            if true_board.turn==white:
                memory.own_move(action,white)
                lines.append('move '+action)
            true_board.push(true_board.parse_uci(action))
    run=subprocess.run([binary,seat,str(game['seed'])],input='\n'.join(lines)+'\n',text=True,capture_output=True)
    if run.returncode:
        raise ValueError(f'{path}: native error {run.stderr[-800:]}')
    output=iter(run.stdout.splitlines())
    for t,e in examples.items():
        cmd,ply,n,k,overflow,restored=next(output).split()
        assert cmd=='Q' and int(ply)==t
        roots=[]; edges=[]
        for i in range(int(k)):
            tag,labels,rest=next(output).split(' ',2)
            signatures,fen=rest.split('|')
            assert tag=='B'
            y=np.frombuffer(labels.encode(),dtype=np.uint8)-48
            targets=set(filter(None,signatures.split(',')))
            if i==0:
                b=FowBoard(fen)
                assert observation(b,white)==frames[t][seat]
                assert np.array_equal(placement(b,white),y) and replies(b)==targets
            roots.append(y);edges.append(targets)
        e.update(roots=np.asarray(roots,dtype=np.uint8).reshape(-1,64),edges=edges,pool=int(n),
                 overflow=int(overflow),restores=int(restored),game=game['sha256'],family=game['family'],opponent=game['opponent'])
    assert next(output,None) is None
    return list(examples.values())


def selected(roots,x,forecast,noise):
    n=len(roots); count=min(32,n)
    if n<=32:
        return np.tile(np.arange(n),(len(noise),1))
    weights=np.full(n,1/n)
    if forecast is not None:
        squares=np.flatnonzero(x[0]==13)
        scores=np.log(forecast[squares,roots[:,squares]].clip(1e-9,1)).sum(1)/4
        weights_raw=np.exp(scores-scores.max())
        weights=.25/n+.75*weights_raw/weights_raw.sum()
    return np.argpartition(noise+np.log(weights),-count,axis=1)[:,-count:]


def grade(e,forecasts,draws):
    roots=e['roots']
    rng=np.random.default_rng(e['seed'])
    noise=rng.gumbel(size=(draws,len(roots)))
    arms={name:selected(roots,e['x'],p,noise) for name,p in forecasts.items()}
    arms['ceiling']=np.arange(len(roots))[None,:]
    sealed={name:hashlib.sha256(np.asarray(ix,dtype='<i4').tobytes()).hexdigest() for name,ix in arms.items()}
    king=np.flatnonzero(e['truth']==6).item()
    hidden=e['x'][0,king]==13
    threats=e['replies']; safe=e['legal']-{s.split('.')[0] for s in threats}
    metrics={}
    for arm,replicates in arms.items():
        covered=[]; recall=[]; fpr=[]
        for ix in replicates:
            seen=set().union(*(e['edges'][i] for i in ix))
            covered.append(float(np.any(roots[ix,king]==6)))
            if threats:recall.append(len(threats&seen)/len(threats))
            if safe:fpr.append(len(safe&{s.split('.')[0] for s in seen})/len(safe))
        metrics[arm]=dict(king=float(np.mean(covered)) if hidden else None,
            threat=float(np.mean(recall)) if recall else None, falseAlert=float(np.mean(fpr)) if fpr else None)
    return {**{k:e[k] for k in ('game','family','ply','pool','restores','overflow','panels','opponent')},
            'candidateBoards':len(roots),'trueThreats':len(threats),'drawHashes':sealed,'metrics':metrics}


def summarize(rows):
    rng=np.random.default_rng(2248238888)
    panels={'silent':[r for r in rows if 'silent' in r['panels']],
            'representative':[r for r in rows if 'representative' in r['panels']],
            'wideSilent':[r for r in rows if 'silent' in r['panels'] and r['pool']>32]}
    arms=('ordinary','fork','parent','uniform','ceiling')
    result={}
    for panel,records in panels.items():
        result[panel]={}
        for metric in ('king','threat','falseAlert'):
            valid=[r for r in records if r['metrics']['fork'][metric] is not None]
            if not valid:
                result[panel][metric]={'positions':0};continue
            groups=defaultdict(list)
            for r in valid:
                groups[r['game']].append(r)
            matrix=np.asarray([[np.mean([r['metrics'][a][metric] for r in games]) for a in arms]
                               for games in groups.values()])
            fams=[g[0]['family'] for g in groups.values()]
            keys=sorted(set(fams))
            sums=np.array([(matrix[np.array(fams)==f,1]-matrix[np.array(fams)==f,0]).sum() for f in keys])
            sizes=np.array([fams.count(f) for f in keys])
            ids=rng.integers(len(keys),size=(4000,len(keys)))
            ci=np.quantile(sums[ids].sum(1)/sizes[ids].sum(1),[.025,.975]).tolist()
            result[panel][metric]=dict(positions=len(valid),games=len(groups),families=len(keys),
                scores=dict(zip(arms,matrix.mean(0).tolist())),difference=float((matrix[:,1]-matrix[:,0]).mean()),interval=ci)
    return result
