"""Measure realized risk and playable headroom under the registered private trigger."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def summarize(rows):
    groups=defaultdict(list);den=Counter()
    for r in rows:
        den['games']+=1
        if 'exclude' in r:den['excluded']+=1;continue
        den['searchedTurns']+=r['searched'];den['eligible']+=r['eligible']
        pair=r['pair'];groups[pair].extend(r['triggered'])
        if r['triggered']:
            den['gamesReached']+=1
            category='draws' if r['result']=='1/2-1/2' else ('wins' if (r['color']=='white')==(r['result']=='1-0') else 'losses')
            den[category]+=1
    packed=[];triggers=[]
    for v in groups.values():
        triggers.extend(v)
        packed.append((len(v),sum(x[-1] for x in v),sum(x[4] for x in v)))
    if not triggers:return dict(counts=dict(den),triggerPairs=0,qualified=False)
    stats=np.array(packed)
    n,lost,predicted=stats.sum(axis=0)
    rng=np.random.default_rng(761193)
    boot=stats[rng.integers(len(stats),size=(10000,len(stats)))].sum(axis=1)
    keep=boot[:,0]>0
    interval=np.quantile((boot[keep,1]-boot[keep,2])/boot[keep,0],[.025,.975]).tolist()
    pairs=int((stats[:,0]>0).sum())
    return dict(counts=dict(den),triggers=int(n),immediateKingLosses=int(lost),expectedDeaths=predicted,
                triggerPairs=pairs,observedRisk=lost/n,predictedRisk=predicted/n,excessRisk95=interval,
                meanBank=float(np.mean([r[2] for r in triggers])),meanSecondsUsed=float(np.mean([r[3] for r in triggers])),
                qualified=bool(pairs>=15 and lost>=8 and den['wins']>=8))


if __name__=='__main__':
    src,dest=map(Path,sys.argv[1:])
    groups=defaultdict(list);seen=set()
    for line in gzip.open(src):
        r=json.loads(line);key=(r['study'],r['slot'])
        if key in seen:raise ValueError(('duplicate',key))
        seen.add(key);groups[r['study']].append(r)
    results={k:summarize(v) for k,v in sorted(groups.items())}
    if len(groups)!=6:raise ValueError('Incomplete panels')
    with dest.open('x') as f:json.dump(dict(sha256=hashlib.sha256(src.read_bytes()).hexdigest(),panels=results,
        forkGate=results['v11rc7-confirm-v10']['qualified']),f,indent=2,allow_nan=False)
