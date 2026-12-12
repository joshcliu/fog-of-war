"""Independent distribution and queue-phase audit for endpoint-first scheduling."""
import argparse
import copy
import gzip
import json
import math
import hashlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_frontier.checks import targets,check,monotone
from benchmarks.weighted_frontier.incremental_checks import Oracle
from benchmarks.endpoint_first.phase_checks import phase_check


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan.get('remoteHashes',{})}
    for name,digest in pins.items():assert sha(ROOT/name)==digest,name
    artifacts=read(out/'artifacts.json')
    for name,digest in artifacts.items():assert sha(out/name)==digest,name
    cases=read(out/'cases.json');assert len(cases)==2*len(plan['seeds'])+len(plan['special'])
    lanes=[sorted(lane) for lane in read(out/'hardware.json')['lanes']]
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    checks=records=retired=0;max_tv=0.;negative=None;merges=0;full_checks=0;recreated=0;retired_ahead=0;catchup=refinement=fairness=0
    for case in cases:
        for model in (0,1):
            gold=targets(case,model,odds,head)
            receipt=read(out/f"case-{case['id']}-m{model}.json")
            assert receipt['parentParity']['passed'] and receipt['parentParity']['boundaries']>0
            assert receipt['affinity'] in lanes
            assert receipt['elapsed']<=plan['caseSeconds']
            assert receipt['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
            assert {c['mode'] for c in receipt['checks']}=={'breadth','mixed','mass','stream','compact','late','late_recreated','catchup'}
            for result in receipt['checks']:
                mode=result['mode'];count=0;seen_reset=False;oracle=Oracle(gold);previous=None
                schedule={'breadth':0,'mixed':2,'mass':4}.get(mode,5)
                name=f"trace-{case['id']}-m{model}-{mode}.jsonl.gz";assert name in artifacts
                with gzip.open(out/name,'rt') as handle:
                    for line in handle:
                        row=json.loads(line);depth=row['stats']['events'];count+=1
                        assert 1<=depth<=len(gold)-1
                        assert row['frontier']['capacityBlocked']==0
                        if mode.startswith('late'):assert row['scale'] in (.25,1.)
                        else:assert abs(row['scale']-math.exp(-row['stats']['logEvidence']))<1e-10*row['scale']
                        explicit=bool((count-1)%plan['fullReadoutInterval']==0 or not row['stats']['pending'] or row['reset'])
                        assert row['explicitTV']==explicit
                        if negative is None and row['bounds']['current']>0:
                            negative=(copy.deepcopy(oracle),copy.deepcopy(row))
                        phase_check(previous,row,schedule);previous=row
                        oracle.accept(row)
                        if explicit:
                            rows=[[f,r,v] for (f,r),v in sorted(oracle.current.items())]
                            assert hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()==row['snapshotSha256']
                            # Use the original full-vector audit independently of
                            # the incremental arithmetic at every full checkpoint.
                            target={k:v*row['scale'] for k,v in gold[depth].items()}
                            outcome=check(dict(row,rows=rows),target)
                            max_tv=max(max_tv,outcome['tv'] or 0)
                        if row['reset']:seen_reset=True
                assert count==result['records'] and seen_reset
                assert row['stats']==result['stats'] and row['frontier']==result['frontier']
                assert row['stats']['pending']==0 and row['bounds']['unresolved']==0
                assert depth==len(case['events'])
                if mode.startswith('late'):assert row['scale']==1.
                assert oracle.full_checks==result['fullReadoutChecks']
                assert oracle.changed==result['changedEntries']
                if mode=='late_recreated':assert result['recreatedRetiredSeed'];recreated+=1
                else:assert not result['recreatedRetiredSeed']
                assert result['schedule']==row['schedule']
                catchup+=row['schedule']['catchup'];refinement+=row['schedule']['refinement'];fairness+=row['schedule']['fairness']
                retired_ahead+=result['retiredAhead']
                full_checks+=oracle.full_checks
                retired+=row['frontier']['retired'];merges+=row['stats']['merges'];records+=count;checks+=1
    assert catchup>0 and refinement>0 and fairness>0
    assert retired>0 and merges>0 and retired_ahead>0 and recreated==2*len(cases)
    # Mutation controls prove this audit rejects lost completed mass and an
    # understated likelihood envelope, rather than merely reading passed flags.
    before,row=negative
    bad=copy.deepcopy(row);bad['bounds']['upper']=0.
    try:copy.deepcopy(before).accept(bad)
    except AssertionError:pass
    else:raise AssertionError('accepted corrupt likelihood bound')
    bad=copy.deepcopy(row);bad['deltaRows'][0][2]*=2
    try:copy.deepcopy(before).accept(bad)
    except AssertionError:pass
    else:raise AssertionError('accepted double-counted completed mass')
    cap=read(out/'capacity.json');assert cap['passed'] and cap['resumedWithoutRerun']
    assert cap['stats']['states']==1 and cap['frontier']['retired']==1
    return dict(passed=True,parentParityComparisons=2*len(cases),sourcePins=len(pins),artifactPins=len(artifacts),checks=checks,
                boundaryRecords=records,retiredObjects=retired,transpositionMerges=merges,
                maximumObservedPartialTV=max_tv,mutationControls=2,recomputedWithoutNativeCode=True,
                dominationProofAtEveryBoundary=True,fullReadoutChecks=full_checks,
                catchupServices=catchup,refinementServices=refinement,fairnessServices=fairness,retiredAhead=retired_ahead,recreatedSeedComparisons=recreated,numericallyCertified=False,tolerance=1e-10,playingStrength=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    from benchmarks.compute_slot import compute_slot
    with compute_slot('independent anytime frontier artifact review'):save(a.output,review(a.plan))
