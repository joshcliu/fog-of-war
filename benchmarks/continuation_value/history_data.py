"""Root-outcome records from sealed private protocol, not referee boards."""
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
ALPHABET='?-'+'PNBRQKpnbrqk'
POLICIES=('discovery','continual','random','cold','fogitos-v5')


def private_rows(events, side):
    observations=[];own=[];clock=None
    for index,e in enumerate(events):
        if e['side']!=side:continue
        text=e['text']
        if e['direction']=='input':
            if len(text)==64 and set(text)<=set(ALPHABET):observations.append(text)
            else:
                try:clock=float(text)
                except ValueError:pass
        elif e['direction']=='output' and text.startswith('move '):
            action=text.split()[1]
            assert observations and clock is not None
            yield dict(eventIndex=index,ply=e['ply'],observations=list(observations),
                       ownMoves=list(own),action=action,clock=clock)
            own.append(action)


def export(inventory, output):
    records=[];empty=[]
    for game in inventory['games']:
        replay=json.loads((ROOT/game['files']['replay.json']).read_text())
        metrics=[json.loads(x) for x in (ROOT/game['files']['candidate-metrics.jsonl']).read_text().splitlines()]
        metric={r['ply']:r for r in metrics if 'move' in r};before=len(records)
        # The label is read separately; frames and diagnostics never enter inputs.
        target=.5 if replay['result']=='1/2-1/2' else float((replay['result']=='1-0')==(game['side']=='white'))
        for row in private_rows(replay['protocol']['events'],game['side']):
            if not 24<=row['ply']<=120:continue
            m=metric[row['ply']]; assert m['move']==row['action']
            value=m.get('search',{}).get('value')
            assert value is None or math.isfinite(value)
            # Explicit allowlist. This is a root state/outcome model: search
            # value is not misrepresented as a Q value for the chosen action.
            features=dict(side=game['side'],observations=row['observations'],ownMoves=row['ownMoves'],
                action=row['action'],clock=row['clock'],ply=row['ply'],ownPolicy=game['ownPolicy'],
                opponentPolicy=game['opponentPolicy'],searchValue=value,currentWorlds=m['currentWorlds'])
            records.append(dict(id=game['id']+':'+str(row['ply']),game=game['id'],group=game['group'],
                split=game['split'],features=features,label=target,eventIndex=row['eventIndex'],
                diagnostic=dict(source=m['source'],error=m.get('error'))))
        if before==len(records):empty.append(game['id'])
    result=dict(records=records,noEligibleTurnGames=empty,featuresFromPrivateInputsOnly=True,
                label='Actual outcome under recorded continuation policies; not counterfactual/equilibrium value',
                strengthEvidence=False)
    with output.open('x') as f:json.dump(result,f,allow_nan=False);f.write('\n')
    return result


def encode(feature, history=True):
    """Only private observations/own action and declared private scalar metadata."""
    import numpy as np
    allowed={'side','observations','ownMoves','action','clock','ply','ownPolicy','opponentPolicy','searchValue','currentWorlds'}
    assert set(feature)==allowed
    observations=feature['observations'];assert observations
    memory=['?']*64;last=[-1]*64
    for t,view in enumerate(observations):
        assert len(view)==64 and set(view)<=set(ALPHABET)
        for sq,c in enumerate(view):
            if c!='?':memory[sq]=c;last[sq]=t
    current=observations[-1];channels=np.zeros((29,8,8),dtype=np.float32)
    black=feature['side']=='black';assert feature['side'] in ('white','black')
    for sq,c in enumerate(current):
        dst=sq^56 if black else sq
        canonical=lambda p:p.swapcase() if black else p
        channels[ALPHABET.index(canonical(c)),dst//8,dst%8]=1
        remembered=memory[sq] if history else c
        channels[14+ALPHABET.index(canonical(remembered)),dst//8,dst%8]=1
        age=(len(observations) if last[sq]<0 else len(observations)-1-last[sq]) if history else 0
        channels[28,dst//8,dst%8]=min(1.,math.log1p(age)/math.log(257))
    action=feature['action'];assert len(action) in (4,5)
    a=np.zeros(133,dtype=np.float32)
    for k,s in enumerate((action[:2],action[2:4])):
        sq=ord(s[0])-97+8*(int(s[1])-1);assert 0<=sq<64
        if black:sq^=56
        a[k*64+sq]=1
    a[128+('qrbn'.index(action[4])+1 if len(action)==5 else 0)]=1
    value=feature['searchValue']
    scalars=[0. if value is None else max(-1,min(1,value)),float(value is None),
             min(2.,max(0.,feature['clock']/180)),feature['ply']/120,
             math.log1p(feature['currentWorlds'])/math.log(262145),float(black)]
    scalars += [sum(c==piece for c in (current.swapcase() if black else current))/8 for piece in ALPHABET]
    for name in ('ownPolicy','opponentPolicy'):
        assert feature[name] in POLICIES
        scalars += [float(feature[name]==p) for p in POLICIES]
    numeric=np.array(scalars,dtype=np.float32)
    assert numeric.shape==(30,) and np.isfinite(numeric).all()
    return channels,a,numeric


def group_weights(records):
    from collections import Counter
    turns=Counter(r['game'] for r in records)
    games=Counter({g:len({r['game'] for r in records if r['group']==g}) for g in {r['group'] for r in records}})
    return [len(records)/(len(games)*games[r['group']]*turns[r['game']]) for r in records]


def contracts():
    import numpy as np
    first='?'*63+'q';current='K'+'?'*63
    f=dict(side='white',observations=[first,current],ownMoves=['a1a2'],action='a1b1',clock=180.,
           ply=24,ownPolicy='discovery',opponentPolicy='fogitos-v5',searchValue=.1,currentWorlds=50)
    a=encode(f,True);b=encode(f,False)
    assert not np.array_equal(a[0],b[0]) and np.array_equal(a[0][:14],b[0][:14])
    assert a[0][14+ALPHABET.index('q'),7,7]==1 and a[0][28,7,7]>0
    for banned in ('board','fen','opponentMoves','result','seed','group'):
        try:encode(dict(f,**{banned:'forbidden'}))
        except AssertionError:pass
        else:raise AssertionError('Referee/provenance field admitted: '+banned)
    e=[dict(side='white',direction='input',text=current,ply=24),
       dict(side='black',direction='input',text='q'*64,ply=24),
       dict(side='white',direction='input',text='180',ply=24),
       dict(side='white',direction='output',text='move a1b1',ply=24)]
    r=list(private_rows(e,'white'))[0]
    assert r['observations']==[current] and r['ownMoves']==[]
    e += [dict(side='white',direction='input',text='r'*64,ply=25)]
    assert list(private_rows(e,'white'))[0]==r
    weights=group_weights([dict(game='a',group='x'),dict(game='a',group='x'),
                          dict(game='b',group='x'),dict(game='c',group='y')])
    assert sum(weights[:3])==sum(weights[3:])==2
    return dict(passed=True,privateAllowlist=True,pastMemory=True,futureAndOtherRoleIsolation=True,equalGroupWeight=True)
