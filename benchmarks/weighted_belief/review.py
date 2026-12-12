"""Recompute probability evidence using Python rules, without loading native code."""
import argparse
import gzip
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_belief import reference as ref


def review(path):
    plan=read(path);out=ROOT/plan['output']
    assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan.get('remoteHashes',{})}
    for name,digest in pins.items():assert sha(ROOT/name)==digest,name
    artifacts=read(out/'artifacts.json')
    for name,digest in artifacts.items():assert sha(out/name)==digest,name
    cases=read(out/'cases.json');assert len(cases)==2*len(plan['seeds'])+len(plan['special'])
    assert len({c['id'] for c in cases})==len(cases)
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    lanes=read(out/'hardware.json')['lanes'];checks=[]
    for case in cases:
        for model in (0,1):
            table=ref.initial(case['fen'],case.get('repetitions',''))
            for event in case['events']:
                table=ref.step(table,event,case['side'],model,odds,head)
            total=math.fsum(table.values())
            receipt=read(out/f"case-{case['id']}-model{model}.json")
            assert receipt['affinity'] in [sorted(lane) for lane in lanes]
            assert receipt['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
            assert len(receipt['checks'])==6
            for mode in ('breadth','deep','mixed','stream','compact','late'):
                name=f"evidence-{case['id']}-model{model}-{mode}.json.gz"
                assert name in artifacts
                with gzip.open(out/name,'rt') as handle:
                    import json
                    evidence=json.load(handle)
                actual={(fen,reps):mass for fen,reps,mass in evidence['rows']}
                assert len(actual)==len(evidence['rows'])
                assert evidence['stats']['pending']==0 and evidence['stats']['events']==len(case['events'])
                target=table
                if mode=='compact':
                    target={k:v/total for k,v in table.items()} if total else {}
                    if total:assert abs(evidence['stats']['logEvidence']-math.log(total))<1e-10
                checked=ref.compare(actual,target)
                original=next(r for r in receipt['checks'] if r['mode']==mode)
                assert original['states']==checked['states'] and original['model']==model
                if mode=='mixed':assert original['pauses']>0
                checks.append(dict(case=case['id'],mode=mode,model=model,**checked))
    assert len(checks)==12*len(cases)
    return dict(passed=True,sourcePins=len(pins),artifactPins=len(artifacts),
                cases=len(cases),checks=len(checks),maxNormalizedError=max(c['maxNormalizedError'] for c in checks),
                recomputedWithoutNativeCode=True,playingStrength=False,details=checks)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    from benchmarks.compute_slot import compute_slot
    with compute_slot('independent weighted belief artifact review'):
        save(args.output,review(args.plan))
