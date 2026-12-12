"""Post-seal Python-rule audit; never loads the native proposal library."""
import copy
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path
from benchmarks.submission_composition.study import read, sha
from benchmarks.weighted_belief import reference as ref
from benchmarks.frontier_bridge.reference import expected_partition, verify_trial

ROOT=Path(__file__).resolve().parents[2]


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan.get('remoteHashes',{})}
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    sealed=read(out/'sealed.json')
    for name,h in sealed.items():assert sha(out/name)==h,name
    assert sha(out/'bridge.so')==read(out/'build.json')['binarySha256']
    lanes=[sorted(x) for x in read(out/'hardware.json')['lanes']]
    assert len(set(sum(lanes,[])))==len(sum(lanes,[]))
    cases=read(out/'cases.json');odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    count=trials=valid=boundaries=empty=active=overlap=0;negative=None;maximum_error=0.;maxrss=elapsed=0.
    for i,case in enumerate(cases):
        for model in (0,1):
            receipt=read(out/f'result-{i:02}-m{model}.json');assert receipt['affinity'] in lanes
            assert receipt['elapsed']<=plan['caseSeconds'] and receipt['peakRssKiB']/1024**2<plan['resources']['rssGateGiB']
            maxrss=max(maxrss,receipt['peakRssKiB']/1024);elapsed=max(elapsed,receipt['elapsed'])
            assert {v['mode'] for v in receipt['checks']}=={'fresh','partial','overlap','complete'}
            target=ref.initial(case['fen'],case.get('repetitions',''))
            for ev in case['events']:target=ref.step(target,ev,case['side'],model,odds,head)
            cache={}
            for check in receipt['checks']:
                count+=1
                if check['empty']:
                    assert not target;empty+=1;continue
                mode=check['mode'];prefix=f'case-{i:02}-m{model}-{mode}'
                assert check==read(out/(prefix+'.json'))
                gold={k:v*check['scale'] for k,v in target.items()}
                parts=check['parts'];ref.compare(expected_partition(parts,case,model,odds,head),gold)
                active+=any(p['kind']==2 for p in parts)
                overlap+=any(a['kind']==1 and b['kind']==2 and (a['fen'],a['repetitions'],a['depth'])==(b['fen'],b['repetitions'],b['depth']) for a in parts for b in parts)
                upper=math.fsum(p['mass'] for p in parts)
                assert abs(upper-check['bounds']['upper'])<1e-10*max(upper,1e-300)
                sums=defaultdict(float);weights=[];positive=0
                with gzip.open(out/(prefix+'.jsonl.gz'),'rt') as f:
                    for j,line in enumerate(f):
                        row=json.loads(line);assert row['trial']==j
                        key,w=verify_trial(row,parts,case,model,odds,head,cache)
                        if negative is None and w>0:negative=(row,parts,case,model)
                        weights.append(w)
                        if w:sums[key]+=w;positive+=1
                assert len(weights)==plan['trials'] and positive==check['valid']
                assert sums.keys()<=gold.keys()
                error=abs(math.fsum(weights)/len(weights)-math.fsum(gold.values()))
                component=max((abs(sums[k]/len(weights)-v) for k,v in gold.items()),default=0.)
                tolerance=upper*math.sqrt(math.log(2*(len(gold)+1)/plan['perCaseAlpha'])/(2*len(weights)))
                assert max(error,component)<=tolerance
                assert abs(error-check['massError'])<1e-10*max(upper,1e-300)
                assert abs(component-check['maxComponentError'])<1e-10*max(upper,1e-300)
                maximum_error=max(maximum_error,max(error,component)/max(upper,1e-300))
                trials+=len(weights);valid+=positive;boundaries+=check['resumeBoundaries']
    assert active>0 and overlap>0 and valid>0 and boundaries>0
    row,parts,case,model=negative
    bad=copy.deepcopy(row);bad['weight']+=bad['upper']
    try:verify_trial(bad,parts,case,model,odds,head)
    except AssertionError:pass
    else:raise AssertionError('accepted corrupted importance weight')
    bad=copy.deepcopy(row);bad['depth']+=1
    try:verify_trial(bad,parts,case,model,odds,head)
    except AssertionError:pass
    else:raise AssertionError('accepted stale/incompatible endpoint')
    return dict(passed=True,checks=count,trials=trials,positiveTrials=valid,emptyContradictions=empty,
        activeSuffixPartitions=active,overlappingIncrementPartitions=overlap,resumeBoundaries=boundaries,
        maximumAbsoluteMassErrorOverUpper=maximum_error,mutationControls=2,sourcePins=len(pins),sealedFiles=len(sealed),
        maxRssMiB=maxrss,maxCaseSeconds=elapsed,actualParallelLanes=len(lanes),playingStrength=False,
        interpretation='Exact small-case partition expectation and every fixed-N path/weight audited with independent Python rules. Fixed-N unnormalized estimator only; self-normalized and wall-clock-stopped estimates are not claimed unbiased. Sampler borrows an immutable frontier and rejects endpoint changes. No cross-turn sampler transfer or playing integration.')
