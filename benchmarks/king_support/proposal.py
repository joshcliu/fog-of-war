"""Select physical search boards and assign the broad posterior to represented king squares."""
from collections import defaultdict
from itertools import accumulate
from math import ceil, isclose

from benchmarks.conditional_king.policy import predict
from benchmarks.private_danger.histogram import king_square


def quotas(capacities, posterior, slots):
    if not 0 < slots <= sum(capacities) or not all(c>0 for c in capacities):
        raise ValueError("Invalid number of search boards")
    if len(capacities)!=len(posterior) or not all(p>0 for p in posterior):
        raise ValueError("Invalid king posterior")
    # If all represented kings fit, secure one world for each before allocating repeats.
    cover_all = len(capacities)<=slots
    assigned = [1. if cover_all else 0. for _ in capacities]
    limits = capacities if cover_all else [1]*len(capacities)
    remaining = slots-sum(assigned)
    open_slots = {i for i,(a,b) in enumerate(zip(assigned,limits)) if a<b}
    while remaining>1e-12:
        scale = remaining/sum(posterior[i] for i in open_slots)
        filled = [i for i in open_slots if scale*posterior[i]>=limits[i]-assigned[i]]
        if not filled:
            for i in open_slots:
                assigned[i] += scale*posterior[i]
            break
        for i in filled:
            remaining -= limits[i]-assigned[i]
            assigned[i] = float(limits[i])
            open_slots.remove(i)
    assert isclose(sum(assigned),slots)
    return assigned


def systematic(counts, slots, offset):
    if not 0 <= offset < 1:
        raise ValueError("Systematic offset outside [0,1)")
    edges=list(accumulate(counts))
    edges[-1]=float(slots)
    integer_edges=[0, *(ceil(edge-offset) for edge in edges)]
    return [b-a for a,b in zip(integer_edges,integer_edges[1:])]


def select(pool, reader, model, slots, rng):
    """Pool contains distinct retained world indices in uniform random order."""
    groups=defaultdict(list)
    king="k" if reader.white else "K"
    for index,fen in enumerate(pool):
        groups[king_square(fen,king)].append(index)
    counts={s:len(lst) for s,lst in groups.items()}
    if len(counts)==1:
        return list(pool[:slots]),[1.]*slots,counts
    features=reader.features(counts)
    ordered=features["squares"]
    mass=list(map(float,predict(features,model)))
    allocation=quotas([counts[s] for s in ordered],mass,slots)
    selected=systematic(allocation,slots,rng.random())
    represented=sum(p for p,k in zip(mass,selected) if k)
    weighted=[]
    for square,count,p in zip(ordered,selected,mass,strict=True):
        if count:
            # Pool order inside each location is already uniformly random.
            weighted.extend((index,slots*p/(count*represented)) for index in groups[square][:count])
    rng.shuffle(weighted)
    assert len(weighted)==len({i for i,_ in weighted})==slots and isclose(sum(w for _,w in weighted),slots)
    return [pool[i] for i,_ in weighted],[w for _,w in weighted],counts
