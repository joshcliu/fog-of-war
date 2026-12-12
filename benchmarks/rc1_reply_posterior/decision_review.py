"""Score the archived RC1 action separately from its unplayed legal alternatives."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import fmean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_reply_posterior.study import read


def credit(safe,unsafe):
    return float(safe<unsafe)+.5*(safe==unsafe)


def analyze(base):
    report={}
    for panel in ('deadline','submitted'):
        records=[];by_seed=defaultdict(list)
        for q in sorted((base/panel).glob('*/case.json')):
            case=read(q);pred=read(q.parent/'predictions.json');labels=read(q.parent/'labels.json')
            original=ROOT/case['directory']/(case['color']+'.jsonl.gz')
            with gzip.open(original,'rt') as f:trace=list(map(json.loads,f))
            for row in labels:
                index=row['ply']//2;move=trace[index]['move']
                forecasts=pred[str(index)]['moves'];losses=set(row['losses'])
                v=forecasts[move]
                chosen=[(v[i]-(move in losses))**2 for i in (0,2)]
                rank=[]
                for good,vg in forecasts.items():
                    if good in losses:continue
                    for bad in losses:
                        vb=forecasts[bad]
                        rank.append([credit(vg[i],vb[i]) for i in (0,2)])
                delta=[r[1]-r[0] for r in rank]
                r=dict(id=case['game'],seed=case['seed'],ply=row['ply'],move=move,
                    uncertain=0<v[0]<1,exposed=move in losses,allUncertain=bool(row['uncertain']),
                    risks=[v[0],v[2]],chosenError=chosen,rankPairs=len(rank),
                    betterPairs=sum(x>0 for x in delta),worsePairs=sum(x<0 for x in delta),
                    ordering=[fmean(x) for x in zip(*rank)] if rank else None)
                records.append(r);by_seed[r['seed']].append(r)
        def pooled(field,keep):
            families=[]
            for rs in by_seed.values():
                vals=[r[field] for r in rs if keep(r) and r[field] is not None]
                if vals:families.append([fmean(x) for x in zip(*vals)])
            return [fmean(x) for x in zip(*families)] if families else []
        report[panel]=dict(positions=len(records),uncertainAny=sum(r['allUncertain'] for r in records),
            uncertainChosen=sum(r['uncertain'] for r in records),exposedChosen=sum(r['exposed'] for r in records),
            chosenWithinUncertainExposed=sum(r['exposed'] and r['uncertain'] for r in records),
            chosenBrier=pooled('chosenError',lambda r:True),uncertainChosenBrier=pooled('chosenError',lambda r:r['uncertain']),
            immediateRankAccuracy=pooled('ordering',lambda r:True),
            correctRankTransitions=sum(r['betterPairs'] for r in records),incorrectRankTransitions=sum(r['worsePairs'] for r in records),
            examples=sorted([r for r in records if r['uncertain']],key=lambda r:-abs(r['risks'][0]-r['risks'][1]))[:3])
    return report


if __name__=='__main__':
    result=analyze(Path(sys.argv[1]))
    with Path(sys.argv[2]).open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({p:{k:v for k,v in data.items() if k!='examples'} for p,data in result.items()}))
