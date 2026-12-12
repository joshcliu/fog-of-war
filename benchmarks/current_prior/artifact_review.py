"""Independent, data-only post-fetch verification of the completed study."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review(plan_path,status_path):
    plan=read(plan_path);out=ROOT/plan['output'];report=read(out/'review.json')
    status=read(status_path);job=next(j for j in status['jobs'] if j['id']==plan['id'])
    assert job['status']=='completed' and job['exitCode']==0 and not job['processPresent']
    assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan['remoteHashes']}
    for name,digest in pins.items():assert sha(ROOT/name)==digest,name
    sealed=read(out/'sealed.json')
    for name,digest in sealed.items():assert sha(out/name)==digest,name
    assert not (out/'failure.json').exists()
    watch=read(out/'watchdog.json');assert watch['exitCode']==0 and not watch['timedOut']
    assert read(out/'qualification.json')['passed']
    parity=[read(out/f'parity-case-{i:02}.json') for i in range(len(plan['cases']))]
    speed=read(out/'speed-review.json')
    for i in range(2):
        value=statistics.median(c['rows'][i]['speedup'] for c in parity)
        assert value==speed['medianSpeedup'][str(i)]
        for c in parity:
            r=c['rows'][i];assert r['speedup']==r['seconds']['old']/r['seconds']['fast']
    assert all(c['passed'] for c in parity)
    hw=read(out/'hardware.json');lanes=hw['lanes']
    assert len({cpu for lane in lanes for cpu in lane})==4*len(lanes)
    counts=dict(chains=0,selectedHistories=0,matchedTrajectoryPrefixes=0)
    if speed['passed']:
        for name,digest in report['auditSeals'].items():assert sha(out/name)==digest,name
        cases=[read(out/f'audit-case-{i:02}.json') for i in range(len(plan['cases']))]
        assert cases==report['cases'] and all(c['integrityPassed'] for c in cases)
        for case in cases:
            i=case['case'];spec=plan['cases'][i]
            assert (case['id'],case['family'])==(spec['id'],spec['family'])
            all_rows={}
            for arm in ('uniform','prior1','prior2','fast1','fast2'):
                rows=[read(out/f'chain-{i:02}-{arm}-{k}.json') for k in range(plan['chains'])]
                all_rows[arm]=rows
                for k,row in enumerate(rows):
                    assert row['affinity']==sorted(lanes[i%len(lanes)])
                    assert row['seed']==plan['sampleSeed']+i*100000+k*10000
                    assert (row['case'],row['arm'],row['chain'])==(i,arm,k)
                    assert row['initializedFrom']==spec['referencePathId']
                    assert len(row['samples'])==len(row['sweeps'])
                    assert row['policy'] is None or row['policy']['calls']==row['policy']['hits']+row['policy']['inferences']
                    counts['chains']+=1;counts['selectedHistories']+=len(row['samples'])
                assert case['arms'][arm]['auditedOutputs']==sum(len(r['samples']) for r in rows)
            for model in (1,2):
                for old,fast in zip(all_rows[f'prior{model}'],all_rows[f'fast{model}']):
                    n=min(len(old['samples']),len(fast['samples']))
                    assert old['samples'][:n]==fast['samples'][:n]
                    counts['matchedTrajectoryPrefixes']+=n
        for arm,summary in report['summary'].items():
            for field in ('hiddenBrier','occupiedBrier','emptyBrier','kingBrier','riskBrier',
                          'uniquePlacements','uniqueHistories','actualPlacementMass'):
                groups=defaultdict(list)
                for case in cases:
                    row=case['arms'][arm]
                    value=(row['risk']['brier'] if row['risk'] else None) if field=='riskBrier' else row[field]
                    if value is not None:groups[case['family']].append(value)
                value=statistics.mean(statistics.mean(g) for g in groups.values()) if groups else None
                assert value==summary[field],(arm,field)
            assert summary['completedSweeps']==sum(c['arms'][arm]['auditedOutputs'] for c in cases)
        assert report['passed']==all(all(g.values()) for g in report['gates'].values())
    else:
        assert report['noClockComparisons'] and not list(out.glob('chain-*.json'))
    return dict(passed=True,study=plan['id'],pins=len(pins),seals=len(sealed),
        fixedWorkCases=len(parity),lanes=len(lanes),**counts,
        advancementPassed=report['passed'],playingStrength=False,defaultChanged=False,
        statusCheckedAt=status['checkedAt'],supervisor=job['pid'],
        protocolSha256=sha(plan_path),reviewSha256=sha(out/'review.json'),
        artifactReviewerSha256=sha(__file__))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--status',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    with compute_slot('local compact-prior artifact review'):
        result=review(args.plan,args.status)
        with args.out.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
        print(json.dumps(result))
