"""Post-seal audit: independent chess rules, no native-library execution."""
import copy
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path
from benchmarks.submission_composition.study import read, sha
from benchmarks.persistent_bridge.reference import target, check_partition, verify

ROOT=Path(__file__).resolve().parents[2]


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan.get('remoteHashes',{})}
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    sealed=read(out/'sealed.json')
    for name,h in sealed.items():assert sha(out/name)==h,name
    assert sha(out/'bridge.so')==read(out/'build.json')['binarySha256']
    lanes=[sorted(lane) for lane in read(out/'hardware.json')['lanes']]
    assert len(set(sum(lanes,[])))==len(sum(lanes,[]))
    cases=read(out/'cases.json');odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    trials=streams=boundaries=parity=empty=revoked=0;maxdistinct=0;maxrss=maxelapsed=0.;negative=None
    for i,case in enumerate(cases):
        for model in (0,1):
            receipt=read(out/f'result-{i:02}-m{model}.json');assert receipt['affinity'] in lanes
            assert receipt['elapsed']<=plan['caseSeconds'] and receipt['peakRssKiB']/1024**2<plan['resources']['rssGateGiB']
            maxrss=max(maxrss,receipt['peakRssKiB']/1024);maxelapsed=max(maxelapsed,receipt['elapsed'])
            gold=target(case,model,odds,head);cache={}
            for check in receipt['checks']:
                if check['mode']=='parity':
                    assert check['passed'] and check['trials']==plan['parityTrials'];parity+=check['trials'];continue
                assert check['mode']=='complete'
                if check['empty']:assert not gold;empty+=1;continue
                check_partition(check['source'],case,model,odds,head)
                weights=[];sums=defaultdict(float)
                with gzip.open(out/f'samples-{i:02}-m{model}.jsonl.gz','rt') as handle:
                    for j,line in enumerate(handle):
                        row=json.loads(line);assert row['trial']==j
                        key,w=verify(row,check['source'],case,model,odds,head,cache)
                        weights.append(w)
                        if w:sums[key]+=w
                assert len(weights)==check['trials']==plan['trials'] and len(sums)==check['distinct']
                assert sums.keys()<=gold.keys()
                upper=math.exp(check['source']['logEvidence'])*math.fsum(p['mass'] for p in check['source']['parts'])
                tolerance=upper*math.sqrt(math.log(2*(len(gold)+1)/plan['perCaseAlpha'])/(2*len(weights)))
                error=abs(math.fsum(weights)/len(weights)-math.fsum(gold.values()))
                component=max((abs(sums.get(k,0.)/len(weights)-v) for k,v in gold.items()),default=0.)
                assert max(error,component)<=tolerance
                assert math.isclose(error,check['massError'],abs_tol=1e-14)
                assert math.isclose(component,check['componentError'],abs_tol=1e-14)
                trials+=len(weights);maxdistinct=max(maxdistinct,len(sums))
            records=read(out/f'streams-{i:02}-m{model}.json')
            assert len(records)==receipt['streams']==(3*plan['streamTrials'] if case.get('generated') else 0)
            for record in records:
                check_partition(record['source'],case,model,odds,head)
                _,w=verify(record['row'],record['source'],case,model,odds,head,cache)
                assert record['state']['synchronizations']>0 and record['state']['indexRebuilds']>0
                assert record['parentStats']['compactions']>0
                if record['mode']=='unread':
                    assert record['state']['revokedPublications']>0 and record['state']['extensions']>0
                    revoked+=record['state']['revokedPublications']
                if w and negative is None:negative=(record,case,model)
                streams+=1;boundaries+=record['sliceBoundaries']
    assert streams>0 and boundaries>0 and revoked>0 and parity>0 and empty>0
    record,case,model=negative
    for field in ('globalLogWeight','targetDepth','sourceLogEvidence'):
        bad=copy.deepcopy(record['row']);bad[field]+=1
        try:verify(bad,record['source'],case,model,odds,head)
        except AssertionError:pass
        else:raise AssertionError('corrupted '+field+' accepted')
    return dict(passed=True,caseModelPairs=2*len(cases),fixedDrawTrials=trials,
        crossObservationTrials=streams,singleServiceResumeBoundaries=boundaries,
        legacyAndStaticParityTrials=parity,contradictoryCompletedFrontiers=empty,
        stalePublicationsRevoked=revoked,maxActuallySampledDistinct=maxdistinct,
        mutationControls=3,sourcePins=len(pins),sealedFiles=len(sealed),actualParallelLanes=len(lanes),
        maxRssMiB=maxrss,maxCaseSeconds=maxelapsed,playingStrength=False,
        interpretation='Standalone cross-observation mechanics and global likelihood accounting. Completed current samples only; in-flight tasks survive parent compaction and history extension. No authentic-history forecast gate, actor integration, or strength claim.')
