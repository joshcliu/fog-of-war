"""Independently check the published file hashes and matched diagnostic outcomes."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
from statistics import mean,median

import numpy as np

from study import ROOT, predict, KEYS


OUT=ROOT/'results/sketch5-v7-parent-priority-2026-11-23-v1'


def concordance(scores,labels):
    """Probability a random survivor outranks a random nonsurvivor, ties worth half."""
    positives=int(labels.sum());negatives=len(labels)-positives
    if not positives or not negatives:return None
    order=np.argsort(scores);scores=scores[order];labels=labels[order]
    total=0;below=0
    for score in np.unique(scores):
        same=labels[scores==score];n=len(same)-same.sum();total+=same.sum()*(below+n*.5);below+=n
    return float(total/(positives*negatives))


def review():
    plan=json.loads((OUT/'protocol.json').read_bytes())
    locked=json.loads((OUT/'locked.json').read_bytes())
    assert sha256((OUT/'model.txt').read_bytes()).hexdigest()==locked['model']
    tree=[(int(f),int(c),int(l),int(r),float(v)) for f,c,l,r,v in (s.split() for s in (OUT/'model.txt').read_text().splitlines())]
    families=set()
    for group in plan['cohorts'].values():
        for case in group:
            op=tuple(case['opening']);assert op not in families;families.add(op)
    ranks=[]
    for file in sorted((OUT/'validation').glob('*/output.txt')):
        raw=np.loadtxt(file,dtype=int,ndmin=2)
        scores=np.array([predict(tree,r[:-1]) for r in raw])
        ranks.append(dict(origin=file.parent.name,rows=len(raw),survival=float(raw[:,-1].mean()),auc=concordance(scores,raw[:,-1])))
    report=json.loads((OUT/'result.json').read_bytes())
    examples={};data=[];closed=Counter()
    for panel in ('native','otherFamilies'):
        for i,case in enumerate(plan['cohorts'][panel]):
            d=OUT/panel/str(i);entry=json.loads((d/'audit.json').read_bytes())
            assert entry['case']==case
            arms=entry['arms']
            for line in (d/'output.txt').read_text().splitlines():
                mode,*parts=line.split()
                assert all(abs(arms[mode][k]-float(value))<1e-7 for k,value in zip(KEYS,parts,strict=True))
            assert arms['full']['active']==case['expected'] and arms['full']['nextActive']==case['expectedNext']
            closed[panel]+=1
            key=f"{arms['model']['nextPlacement']}-{arms['uniform']['nextPlacement']}"
            if key not in examples: examples[key]=dict(panel=panel,folder=case['folder'],side=case['side'],turn=case['turn'],arms=arms)
            data.append(arms)
    assert sum(closed.values())==report['origins']
    for m in ('full','uniform','evidence','model'):
        for key,val in report['pooled'][m].items():assert abs(val-sum(r[m][key] for r in data))<1e-6
    auc=[r['auc'] for r in ranks if r['auc'] is not None]
    return dict(checkedOpenings=len(families),testCases=closed,validationOrigins=ranks,withinOriginMeanAuc=mean(auc) if auc else None,
                medianTestParents=median(r['full']['parents'] for r in data),modelHash=locked['model'],examples=examples)


if __name__=='__main__':
    output=ROOT/'results/local-v7-parent-priority-audit-2026-11-23-v1.json'
    text=json.dumps(review(),indent=2)+'\n'
    if output.exists():assert output.read_text()==text
    else:output.write_text(text)
