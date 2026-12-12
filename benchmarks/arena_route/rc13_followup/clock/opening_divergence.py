"""Compare only the development opening prefixes of the T2/T3 clock study."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys


def allowance(arm, bank, belief):
    available = bank - belief
    cap, reserve, share = {'T2':(3.5,30,12), 'T3':(3.5,12,12), 'stock':(8,30,20)}[arm]
    guarded = max(1., min(cap,(available-reserve)/share))
    return min(guarded,max(.01,(available-.5)/2))


def load(folder, index, pair, color, arm, seed):
    slot = f'{arm}-{pair:03d}-{color}'
    row = index[arm,pair,color]
    if row['infra'] or row['failedSide'] or (row['candidateSeed'],row['opponentSeed'])!=(seed+pair,seed+pair+1000000):
        raise ValueError(('Invalid slot', slot))
    game = json.load(gzip.open(folder/'games'/(slot+'.json.gz')))
    frames = game['frames']
    if frames[0]['clocks'] != [180,180] or game['timeControl'] != {'baseSeconds':180,'incrementSeconds':2}:
        raise ValueError(('Clock mismatch',slot))
    turns = []
    for role in ('candidate','opponent'):
        first = int((color=='black') == (role=='candidate'))
        seat = ('white','black')[first]
        metrics = [json.loads(s) for s in (folder/'metrics'/(slot+'.'+role+'.jsonl')).read_text().splitlines()]
        for i, ply in enumerate(range(first,min(len(frames)-1,20),2)):
            m = metrics[i]
            if m['decision'] != i+1 or m['move'] != frames[ply+1]['move'] or abs(m['bank']-frames[ply]['clocks'][first])>1e-4:
                raise ValueError(('Private trace mismatch',slot,ply))
            available = {p:allowance(p,m['bank'],m.get('beliefSeconds',0.)) for p in ('T2','T3','stock')}
            turns.append((ply,dict(move=m['move'],source=m['decisionSource'],seat=role,
                view=frames[ply][seat],bank=m['bank'],iterations=m.get('iterations'),expansions=m.get('expansions'),
                scheduled=available[arm if role=='candidate' else 'stock'],
                swapDelta=(available['T3']-available['T2']) if role=='candidate' else 0.)))
    return [v for _,v in sorted(turns)], [frames[0][s] for s in ('white','black')]


def study(root,planpath):
    plan = json.loads(planpath.read_text())
    manifest = json.loads((root/'manifest.jsonl').read_text().splitlines()[-1])
    if (manifest['plan']!=plan['id'] or plan['candidatePackage']!=plan['opponentPackage'] or
        Path(plan['candidatePackage']).name!='v11-rc13' or set(plan['arms'])!={'T2','T3'} or
        plan['clock']!=[180,2] or plan['firstSeed']!=2758000001):
        raise ValueError('Unexpected package or study')
    rows = [json.loads(s) for s in (root/'rows.jsonl').read_text().splitlines()]
    index = {(r['arm'],r['pair'],r['color']):r for r in rows}
    if len(index)!=len(rows):
        raise ValueError('Duplicate natural start')
    reports = []
    for pair in range(10):
        for color in ('white','black'):
            (a,first),(b,second) = [load(root,index,pair,color,arm,plan['firstSeed']) for arm in ('T2','T3')]
            if first!=second:
                raise ValueError('Different opening')
            changed = None
            max_swap = 0.
            common = 0
            for ply,(x,y) in enumerate(zip(a,b),1):
                if x['view']!=y['view'] or x['seat']!=y['seat']:
                    raise ValueError('Different private observations before first different move')
                max_swap = max(max_swap,abs(x['swapDelta']),abs(y['swapDelta']))
                if x['move'] != y['move']:
                    changed = dict(ply=ply,firstMover=x['seat'],arms={
                        arm:{k:v for k,v in m.items() if k not in ('view','seat','swapDelta')}
                        for arm,m in zip(('T2','T3'),(x,y))})
                    break
                common += 1
            if changed is None and len(a)!=len(b):
                raise ValueError('Same moves terminated differently')
            reports.append(dict(pair=pair,color=color,commonPlies=common,firstDifference=changed,
                                maxPolicySwapSeconds=max_swap))
    counts = Counter(r['firstDifference']['firstMover'] if r['firstDifference'] else 'identical' for r in reports)
    return dict(manifestPlan=manifest['plan'],sourcePlanSha256=hashlib.sha256(planpath.read_bytes()).hexdigest(),
                seedColors=reports,counts=counts,swapsWithDifferentAllowance=sum(r['maxPolicySwapSeconds']>1e-6 for r in reports))


if __name__=='__main__':
    print(json.dumps(study(Path(sys.argv[1]),Path(sys.argv[2])),separators=(',',':'),allow_nan=False))
