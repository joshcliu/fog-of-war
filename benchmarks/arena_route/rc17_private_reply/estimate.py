"""Paired color-block score and treatment-minus-reference uncertainty."""
import random
from statistics import fmean


def summarize(rows, spec):
    blocks=spec['pairs']; arms=spec['arms']
    obs={(r['arm'],r['pair'],r['color']):r['points'] for r in rows}
    if len(rows)!=len(obs) or set(obs)!={(a,i,c) for a in arms for i in range(blocks) for c in ('white','black')}:
        raise ValueError('Incomplete or duplicate seed blocks')
    score={a:[(obs[a,i,'white']+obs[a,i,'black'])/2 for i in range(blocks)] for a in arms}
    first,other=arms
    delta=[p-q for p,q in zip(score[first],score[other])]
    rng=random.Random(spec['firstSeed'])
    def effect(x):
        sample=sorted(fmean(rng.choices(x,k=blocks)) for _ in range(20000))
        return dict(mean=fmean(x),ci95=[sample[500],sample[19499]])
    return dict(scores={a:dict(points=sum(score[a])*2,games=2*blocks,
                white=sum(obs[a,i,'white'] for i in range(blocks)),black=sum(obs[a,i,'black'] for i in range(blocks)),
                **effect(score[a])) for a in arms},gain=effect(delta))
