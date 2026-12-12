"""Partial discovery retains every completed probe when its phase expires."""
import random
import time

from research.continual_search.discovery import physical_key


def select(fens,represented,move,side,*,seed,end,limit=4096,additions=8,clock=time.monotonic):
    from referee import FowBoard
    started=clock();rng=random.Random(seed);existing={physical_key(f) for f in represented}
    seen=set(existing);pool=[];buckets={};stopped=False
    for fen in fens:
        if len(pool)>=limit: break
        if clock()>=end: stopped=True;break
        key=physical_key(fen)
        if key in seen: continue
        b=FowBoard(fen);b.push(move);signature=()
        if b.king(not side) is not None:
            king=b.king(side)
            if king is None: raise ValueError('Discovery own king vanished')
            signature=tuple((s,b.piece_type_at(s)) for s in b.attackers(not side,king))
        # Publication only after a complete position check. Input fens come
        # from a uniformly shuffled bounded belief sample; deadline truncation
        # may still bias it. This remains a support oracle, not a posterior.
        seen.add(key);pool.append(fen)
        if signature: buckets.setdefault(signature,[]).append(fen)
    count=min(additions,len(pool));keys=sorted(buckets);rng.shuffle(keys)
    for values in buckets.values(): rng.shuffle(values)
    directed=[];offset=0
    while len(directed)<count:
        changed=False
        for k in keys:
            if offset<len(buckets[k]):
                directed.append(buckets[k][offset]);changed=True
                if len(directed)==count:break
        if not changed:break
        offset+=1
    witness_count=len(directed);chosen=set(directed)
    directed.extend(rng.sample([f for f in pool if f not in chosen],count-len(directed)))
    uniform=random.Random(seed+1).sample(pool,count)
    return dict(directed=directed,random=uniform,processed=len(pool),
        witnessCount=sum(map(len,buckets.values())),selectedWitnesses=witness_count,
        seconds=clock()-started,deadline=stopped,posteriorSampling=False)
