"""Read-only artifact and independent Python-rule audit of the native sampler."""
import gzip
import json
from pathlib import Path
from benchmarks.submission_composition.study import read,sha
from benchmarks.proof_sampler_repair.study import ROOT,check
from benchmarks.proof_sampler_repair import reference as audit


def review(path):
    plan=read(path);out=ROOT/plan['output'];sealed=read(out/'sealed.json')
    assert read(out/'protocol.json')==plan
    lanes=read(out/'hardware.json')['lanes'];assert len(set(sum(lanes,[])))==len(sum(lanes,[]))
    for name,digest in sealed.items():assert sha(out/name)==digest,name
    pins={**plan['hashes'],**plan['remoteHashes']}
    for name,digest in pins.items():assert sha(ROOT/name)==digest,name
    assert sha(out/'proof.so')==read(out/'build.json')['binarySha256']
    from benchmarks.proof_sampler_repair.source_contract import check as source_check
    source_checks={label:source_check(read(out/f'source-contract-{label}.json'),plan) for label in ('negative','corrected')}
    assert source_checks==read(out/'source-accounting.json')
    assert not source_checks['negative']['passed'] and source_checks['corrected']['passed']
    cases=read(out/'cases.json');odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights'];results=[]
    counts=dict(paths=0,proofs=0,removals=0,streams=0,boundaries=0,parityTrials=0)
    atomic=0.;corruptions=0
    for i,case in enumerate(cases):
        for model in (0,1):
            record=read(out/f'result-{i:02}-m{model}.json');assert (record['case'],record['model'])==(i,model)
            assert record['affinity'] in [sorted(lane) for lane in lanes]
            assert record['elapsed']<plan['caseSeconds'] and record['peakRssKiB']<plan['resources']['rssGateGiB']*1024**2
            assert record['faults']==4
            with gzip.open(out/f'evidence-{i:02}-m{model}.json.gz','rt') as f:evidence=json.load(f)
            for j,data in enumerate(evidence['records']):
                result=check(data,case,model,odds,head,dict(plan,trials=plan['parityTrials']) if j==3 else plan)
                for key in ('paths','proofs','removals'):counts[key]+=result[key]
                if j==3:assert not data['proofs'] and not data['removals']
            for data in evidence['streams']:
                result=check(data,case,model,odds,head,plan,False)
                for key in ('paths','proofs','removals'):counts[key]+=result[key]
                snapshots={int(k):v for k,v in data['snapshots'].items()}
                prefix=dict(case,events=case['events'][:data['prefix']])
                for row in data['prime']:audit.verify(row,snapshots,data['proofs'],data['removals'],prefix,model,odds,head)
                counts['paths']+=len(data['prime']);counts['streams']+=1;counts['boundaries']+=data['boundaries']
            for c in record['checks']:
                if c['mode']=='default-off':counts['parityTrials']+=c['trials']
                else:
                    counts['boundaries']+=c['boundaries'];atomic=max(atomic,c['maximumAtomicSeconds'])
            corruptions+=record['corruptions'];results.append(record)
            print('independently audited',i,model,flush=True)
    hits=sum(r['proofHits'] for r in results);dependencies=sum(r['dependencyProofs'] for r in results)
    gates=dict(integrity=True,mechanism=hits>0 and counts['removals']>0 and dependencies>0,
               interruptions=counts['boundaries']>0 and counts['streams']==len(plan['seeds'])*2*2*2*plan['streamSeeds'],
               atomicClock=atomic<=plan['maximumAtomicSeconds'],corruptionRejection=corruptions>0)
    return dict(passed=all(gates.values()),gates=gates,comparisons=len(results),counts=counts,proofHits=hits,
                dependencyProofs=dependencies,maximumAtomicSeconds=atomic,corruptionsRejected=corruptions,
                sourcePins=len(pins),sealedFiles=len(sealed),playingStrength=False,
                sourceAccounting=source_checks,
                interpretation='Mechanics and exact small-case target accounting only. No real-history coverage, runtime improvement or strength claim; no automatic integration or games.')
