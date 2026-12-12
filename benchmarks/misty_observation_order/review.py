"""Passive terminal review: hashes, complete attempts and recomputed paired timing."""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import random
import statistics

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    assert not args.output.exists();plan=read(args.plan);out=ROOT/plan['output']
    for path,h in plan['hashes'].items():assert sha(ROOT/path)==h,path
    job=read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert job['status']=='completed' and job['returncode']==0
    assert job['planSha256']==sha(args.plan) and job['runnerSha256']==sha(ROOT/plan['runner'])
    assert plan['registeredAt']<job['startedAt']<job['finishedAt']
    progress=read(out/'progress.json')
    expected=['prepare','build','parent-parity','candidate-default-off-parity','exact-and-oracle','fixed-work-throughput']
    assert progress['status']=='completed' and progress['active'] is None
    assert [r['id'] for r in progress['attempts']]==expected
    for r in progress['attempts']:
        assert r['status']=='completed' and r['returncode']==0 and r['error'] is None
        assert r['peakRssBytes']<6*2**30
    log=(ROOT/'results/local-jobs'/plan['id']/'run.log').read_text()
    assert 'Acquired compute slot: '+plan['id'] in log and 'Released compute slot: '+plan['id'] in log
    manifest=read(out/'candidate-manifest.json');assert manifest['protocolSha256']==sha(args.plan)
    for path,h in manifest['hashes'].items():assert sha(path)==h,path
    parent=ROOT/plan['source'];target=ROOT/plan['build'];changed=[]
    for path in (target/'source').rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts:
            relative=path.relative_to(target/'source')
            if path.read_bytes()!=(parent/relative).read_bytes():changed.append(str(relative))
    assert sorted(changed)==['fow_rust/src/bounded.rs','fow_rust/src/lib.rs']
    old=(parent/'fow_rust/src/lib.rs').read_text();new=(target/'source/fow_rust/src/lib.rs').read_text()
    start=new.index('fn consistent_with_setup_cheap_first(')
    end=new.index('/// Hot-path observation-consistency check.',start)
    added=new[start:end]
    assert new[:start-1]+new[end:]==old
    restored=added.replace('fn consistent_with_setup_cheap_first(', 'fn consistent_with_setup(',1)
    visibility='    let visible = visible_squares_from_setup(next, perspective);\n    if visible != obs_visibility_mask {\n        return false;\n    }\n\n'
    assert restored.count(visibility)==1
    restored=restored.replace(visibility+'    true\n}', '    true\n}',1)
    body=restored.index(') -> bool {')+len(') -> bool {\n')
    restored=restored[:body]+visibility+restored[body:]
    original=old[old.index('fn consistent_with_setup('):old.index('/// Hot-path observation-consistency check.',old.index('fn consistent_with_setup('))]
    assert restored==original,'The enabled predicate changed more than conjunction order'
    gate=read(out/'gate.json')
    for path,h in gate['results'].items():assert sha(out/path)==h
    parent_result=read(out/'parent-parity/result.json');assert parent_result==read(out/'candidate-default-off-parity/result.json')
    assert parent_result['passed'] and parent_result['cases']==276
    for label in expected[2:]:
        identity=read(out/label/'native-identity.json')
        native=(ROOT/plan['parentNative'] if label=='parent-parity' else target/'native').resolve()
        assert any(p.endswith('.so') for p in identity['modules'])
        for path,h in identity['modules'].items():
            assert Path(path).is_relative_to(native) and sha(path)==h
            assert h==(plan['hashes'][str(Path(path).relative_to(ROOT))] if label=='parent-parity' else manifest['hashes'][path])
    exact=read(out/'exact-and-oracle/result.json')
    assert exact==dict(passed=True,cases=276,interruptedBoundaries=2924,officialSupportOracle=True)
    timing=read(out/'fixed-work-throughput/result.json');ratios=[]
    assert len(timing['cases'])==len(plan['timing']['cases'])==4
    for index,(case,spec) in enumerate(zip(timing['cases'],plan['timing']['cases'])):
        assert case['id']==spec['id'] and len(case['trials'])==plan['timing']['trials']
        private=read(ROOT/spec['privateInput'])
        assert set(private)=={'side','events'}
        for event in private['events']:
            assert set(event)=={'ply','view','ownMove'}
        for repeat,t in enumerate(case['trials']):
            assert t['seed']==plan['timingSeed']+index*100+repeat and t['workUnits']>0
            assert t['parentSeconds']>0 and t['candidateSeconds']>0
            assert t['speedup']==t['parentSeconds']/t['candidateSeconds']
            ratios.append(math.log(t['speedup']))
        assert case['medianSpeedup']==statistics.median(t['speedup'] for t in case['trials'])
    rng=random.Random(plan['bootstrapSeed']);boot=[]
    for _ in range(plan['timing']['bootstrapReplicates']):
        means=[statistics.mean(rng.choices([math.log(t['speedup']) for t in c['trials']],k=len(c['trials']))) for c in timing['cases']]
        boot.append(math.exp(statistics.mean(means)))
    boot.sort();interval=[boot[int(.025*len(boot))],boot[int(.975*len(boot))]]
    speed=math.exp(statistics.mean(ratios))
    assert speed==timing['geometricSpeedup']==gate['geometricSpeedup']
    assert interval==timing['paired95Interval']==gate['paired95Interval']
    useful=speed>=plan['timing']['minimumGeometricSpeedup'] and interval[0]>1 and all(c['medianSpeedup']>=plan['timing']['minimumCaseMedian'] for c in timing['cases'])
    assert useful==timing['useful']==gate['passed'] and gate['defaultOffParity'] and gate['correct']
    assert not any(gate[k] for k in ('newGames','controllerIntegrated','linuxValidated','strengthEvidence','defaultChanged'))
    result=dict(passed=True,checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        planSha256=sha(args.plan),reviewerSha256=sha(__file__),sourcePinsVerified=len(plan['hashes']),
        generatedPinsVerified=len(manifest['hashes']),cases=276,interruptedBoundaries=2924,
        pairedTimings=len(ratios),geometricSpeedup=speed,paired95Interval=interval,gatePassed=useful,
        engineCalls=0,strengthEvidence=False,controllerIntegrated=False,
        limitations='Four development prefixes and short fixed-work timings; no full-turn, Linux or strength claim.')
    args.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
