"""Select by recorded workload and color, before reading outcomes or board labels."""
import collections
import gzip
import json
import random


def enroll(archive):
    games=sorted((archive/'metrics').glob('stock-*.candidate.jsonl'))
    if len(games)!=768:raise ValueError('incomplete stock archive')
    population=collections.Counter()
    stages=collections.defaultdict(collections.Counter)
    eligible=[]
    for f in games:
        _,pair,color=f.name.split('.')[0].split('-')
        prev=None
        choices=[]
        for line in f.read_text().splitlines():
            m=json.loads(line)
            searched=m.get('decisionSource')=='search'
            if searched:
                stage='1-11' if m['decision']<12 else ('12-38' if m['decision']<=38 else '39+')
                for counter in (population,stages[stage]):
                    counter['turns']+=1; counter['capHits']+=m['droppedOnPath']>0
                    counter['droppedPaths']+=m['droppedOnPath']
            if searched and prev and prev.get('decisionSource')=='search' and 12<=prev['decision'] and m['decision']<=38:
                choices.append((m['decision'],m['droppedOnPath'],prev['expansions'],prev['iterations']))
            prev=m
        if choices:eligible.append((int(pair),color,choices))
    rng=random.Random(312012026)
    selected=[]
    pairs=set()
    for stratum in ('pressure','representative'):
        for color in ('white','black'):
            pool=[x for x in eligible if x[1]==color and x[0] not in pairs]
            if stratum=='pressure':
                pool.sort(key=lambda x:(-max(y[1] for y in x[2]),x[0]))
            else:rng.shuffle(pool)
            for pair,_,turns in pool[:6]:
                pairs.add(pair)
                turn=max(turns,key=lambda x:(x[1],-x[0])) if stratum=='pressure' else rng.choice(turns)
                seq,drop,expansions,iterations=turn
                selected.append(dict(pair=pair,color=color,seq=seq,originalDropped=drop,
                                     originalPriorExpansions=expansions,originalPriorIterations=iterations,
                                     stratum=stratum,id=f'stock-{pair:03d}-{color}'))
    if len(pairs)!=24:raise ValueError('missing enrolled pairs')
    return dict(eligibleSeats=len(eligible),games=len(games),population=population,byOwnMove=stages,cases=selected)


def private_turns(archive,case):
    # Emit only our sightings, our historical clocks, and our recorded moves.
    game=json.loads(gzip.decompress((archive/'games'/(case['id']+'.json.gz')).read_bytes()))
    color=case['color']; seat=int(color=='black'); frames=game['frames']
    seq=case['seq'];turns=[]
    for i in range(seq):
        ply=seat+2*i
        views=[frames[0][color]] if not ply else [x[color] for x in frames[ply-1:ply+1]]
        turns.append(dict(views=views,bank=frames[ply]['clocks'][seat],move=frames[ply+1]['move']))
    metrics=[json.loads(s) for s in (archive/'metrics'/(case['id']+'.candidate.jsonl')).read_text().splitlines()]
    if not all(t['move']==metrics[i]['move'] and abs(t['bank']-metrics[i]['bank'])<1.e-4 for i,t in enumerate(turns)):
        raise ValueError(('unaligned private game',case['id']))
    return turns
