"""V2: reconstruct delta-encoded boundary evidence and replay Python rules."""
import argparse
import copy
import gzip
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_frontier.checks import targets,check,monotone


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan.get('remoteHashes',{})}
    for name,digest in pins.items():assert sha(ROOT/name)==digest,name
    artifacts=read(out/'artifacts.json')
    for name,digest in artifacts.items():assert sha(out/name)==digest,name
    cases=read(out/'cases.json');assert len(cases)==2*len(plan['seeds'])+len(plan['special'])
    lanes=[sorted(lane) for lane in read(out/'hardware.json')['lanes']]
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    checks=records=retired=0;max_tv=0.;negative=None;merges=0
    for case in cases:
        for model in (0,1):
            gold=targets(case,model,odds,head)
            receipt=read(out/f"case-{case['id']}-m{model}.json")
            assert receipt['affinity'] in lanes
            assert receipt['elapsed']<=plan['caseSeconds']
            assert receipt['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
            assert {c['mode'] for c in receipt['checks']}=={'breadth','mixed','mass','stream','compact','late'}
            for result in receipt['checks']:
                mode=result['mode'];previous=None;count=0;seen_reset=False;current={}
                name=f"trace-{case['id']}-m{model}-{mode}.jsonl.gz";assert name in artifacts
                with gzip.open(out/name,'rt') as handle:
                    for line in handle:
                        row=json.loads(line);depth=row['stats']['events'];count+=1
                        removed=[tuple(k) for k in row.pop('removedRows')]
                        assert len(removed)==len(set(removed))
                        for key in removed:del current[key]
                        changes=row.pop('deltaRows');assert len(changes)==len({(f,r) for f,r,v in changes})
                        for f,r,v in changes:current[f,r]=v
                        row['rows']=[[f,r,v] for (f,r),v in sorted(current.items())]
                        assert 1<=depth<=len(gold)-1
                        assert row['frontier']['capacityBlocked']==0
                        if mode=='late':assert row['scale'] in (.25,1.)
                        else:assert abs(row['scale']-math.exp(-row['stats']['logEvidence']))<1e-10*row['scale']
                        target={k:v*row['scale'] for k,v in gold[depth].items()}
                        outcome=check(row,target)
                        if not row['reset']:monotone(previous,row)
                        if previous and not row['reset']:assert previous['stats']['events']==depth
                        if row['reset']:seen_reset=True
                        previous=row;max_tv=max(max_tv,outcome['tv'] or 0)
                        if negative is None and row['bounds']['current']>0:negative=(row,target)
                assert count==result['records'] and seen_reset
                assert row['stats']==result['stats'] and row['frontier']==result['frontier']
                assert row['stats']['pending']==0 and row['bounds']['unresolved']==0
                assert depth==len(case['events'])
                if mode=='late':assert row['scale']==1.
                retired+=row['frontier']['retired'];merges+=row['stats']['merges'];records+=count;checks+=1
    assert retired>0 and merges>0
    # Mutation controls prove this audit rejects lost completed mass and an
    # understated likelihood envelope, rather than merely reading passed flags.
    row,target=negative
    bad=copy.deepcopy(row);bad['bounds']['upper']=0.
    try:check(bad,target)
    except AssertionError:pass
    else:raise AssertionError('accepted corrupt likelihood bound')
    bad=copy.deepcopy(row);bad['rows'][0][2]*=2
    try:check(bad,target)
    except AssertionError:pass
    else:raise AssertionError('accepted double-counted completed mass')
    cap=read(out/'capacity.json');assert cap['passed'] and cap['resumedWithoutRerun']
    assert cap['stats']['states']==1 and cap['frontier']['retired']==1
    return dict(passed=True,sourcePins=len(pins),artifactPins=len(artifacts),checks=checks,
                boundaryRecords=records,retiredObjects=retired,transpositionMerges=merges,
                maximumObservedPartialTV=max_tv,mutationControls=2,recomputedWithoutNativeCode=True,
                numericallyCertified=False,tolerance=1e-10,playingStrength=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    from benchmarks.compute_slot import compute_slot
    with compute_slot('independent anytime frontier artifact review'):save(a.output,review(a.plan))
