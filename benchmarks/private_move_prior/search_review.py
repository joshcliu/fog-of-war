"""Independent closed-record review; no search, inference or parameter selection."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_row(row, fixture, iterations):
    assert row['move'] in fixture['legal'] and row['legal']==fixture['legal']
    assert row['fixtureDigest']==hashlib.sha256(json.dumps(fixture,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert row['preparedSupport'] and not row['mainBeliefReconstructed'] and not row['strengthEvidence']
    assert len(set(row['selected']))==32 and set(row['selected'])<=set(fixture['worlds'])
    assert not row['error'] and not row['interrupted']
    assert row['evaluatorFallbacks']==row['evaluatorRestarts']==0
    assert row['seconds']<=5.25
    if row['iterations']:
        assert row['iterations']==iterations and row['roots']==row['selected']
        assert row['rootCalls'][0]==dict(n=32,selectedSearchRoots=True)
        assert row['policy'] and abs(sum(row['policy'].values())-1)<1e-8
        assert all(math.isfinite(p) and 0<=p<=1 for p in row['policy'].values())
        assert all(math.isfinite(v) for v in row['values'].values())
    else:
        assert row['policyAction'].endswith(':pre')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan); out=ROOT/plan['output']; assert not out.exists()
    for name,h in plan['hashes'].items(): assert sha(ROOT/name)==h,name
    study=read(ROOT/plan['studyPlan']); base=ROOT/study['output']
    assert read(base/'progress.json')['status']=='completed'
    assert all(x['status']=='completed' and x['returncode']==0 for x in read(base/'progress.json')['attempts'])
    assert read(base/'preflight-gate.json')['passed']
    forecast=read(ROOT/study['forecastPlan']); forecast_base=ROOT/forecast['output']
    scores={(x['stream'],x['id']):x for x in read(forecast_base/'score/records.json')}
    by_id={}; expected_eligible=[]; censored=small=0
    for stream,seal in zip(forecast['streams'],read(forecast_base/'predict/sealed.json')['streams'],strict=True):
        with gzip.open(forecast_base/'predict'/seal['file'],'rt') as f: forecasts=json.load(f)
        queries=read(ROOT/stream['queries']); targets=read(ROOT/stream['targets'])
        for query,pred,target in zip(queries,forecasts,targets,strict=True):
            key=stream['id']+'/'+query['id']; assert query['id']==pred['id']==target['id']
            if target['censored']: censored+=1; continue
            states={f:s for f,s in pred['prediction']['states'].items() if s['label']==target['observation']}
            if len(states)<=32: small+=1; continue
            expected_eligible.append(key)
            by_id[key]=(query,target,states,scores[stream['id'],query['id']],queries)
    manifest=read(base/'prepare/manifest.json')
    assert [c['id'] for c in manifest['cases']]==expected_eligible
    assert (len(expected_eligible),censored,small)==(91,8,98)
    from referee import FowBoard, observation, fow_moves
    from research.move_prior.private import Stream
    changed=0; decisions=0; times=[]; samples=[]; changed_cases=[]
    for case in manifest['cases']:
        path=base/'prepare'/case['file']; assert sha(path)==case['sha256']; fixture=read(path)
        q,t,states,score,queries=by_id[case['id']]
        assert fixture['worlds']==sorted(states)
        assert fixture['observations']==q['observations']+[t['observation']]
        assert fixture['ply']==q['decisionPly']+2 and fixture['side']==q['color']
        assert fixture['ownMoves']=={str(x['decisionPly']):x['ownMove'] for x in queries if x['decisionPly']<fixture['ply']}
        names=('distinct','uniform_actions','native'); totals={k:sum(x['mass'][k] for x in states.values()) for k in names}
        expected=[.5/len(states)+.5*sum(score['weightsAfter'][k]*states[f]['mass'][k]/totals[k] for k in names) for f in sorted(states)]
        assert max(abs(x-y) for x,y in zip(expected,fixture['weights'],strict=True))<1e-12
        private=Stream(fixture['side']=='white')
        for ply,obs in enumerate(fixture['observations']):
            view=private.observe(obs)
            if view is not None and ply<fixture['ply']: private.record(fixture['ownMoves'][str(ply)])
        assert list(view.moves)==fixture['legal']
        for fen in fixture['worlds']:
            b=FowBoard(fen)
            assert b.turn==private.side and observation(b,private.side)==fixture['observations'][-1]
            assert sorted(m.uci() for m in fow_moves(b))==fixture['legal']
        changes=[]
        for replica in range(2):
            rows=[]
            for arm in ('uniform','weighted'):
                row=read(base/f"probe-{case['index']:03d}-{replica}-{arm}/decision.json")
                check_row(row,fixture,study['iterations'])
                assert row['mode']==arm and row['searchSeed']==study['searchSeeds'][replica]+case['index']*100
                assert row['rootSeed']==study['rootSeeds'][replica]+case['index']*100
                rng=random.Random(int.from_bytes(hashlib.sha256(f"{row['rootSeed']}:common".encode()).digest(),'big'))
                assert row['selected'][:16]==[fixture['worlds'][i] for i in rng.sample(range(len(states)),16)]
                rows.append(row);times.append(row['seconds']);decisions+=1
            assert rows[0]['selected'][:16]==rows[1]['selected'][:16]
            changes.append(rows[0]['move']!=rows[1]['move'])
            if not samples: samples=[rows[0],fixture]
        if all(changes): changed+=1;changed_cases.append(case['index'])
    rejected=[]
    for kind in ('illegal','outside-support','wrong-roots','fallback','invalid-policy'):
        row=deepcopy(samples[0]);fixture=samples[1]
        if kind=='illegal':row['move']='a1a1'
        if kind=='outside-support':row['selected'][0]='not a position'
        if kind=='wrong-roots':row['roots']=list(reversed(row['roots']))
        if kind=='fallback':row['evaluatorFallbacks']=1
        if kind=='invalid-policy':row['policy'][next(iter(row['policy']))]=float('nan')
        try:check_row(row,fixture,study['iterations'])
        except (AssertionError,ValueError):rejected.append(kind)
        else:raise AssertionError('Missed corrupt decision: '+kind)
    gate=read(base/'gate.json')
    assert changed==gate['changedBothReplicates'] and gate['passed']==(changed>=10)
    for name,h in plan['hashes'].items(): assert sha(ROOT/name)==h,name
    result=dict(passed=True,searchImpactGate=gate['passed'],cases=91,decisions=decisions,
        changedBothReplicates=changed,changedCaseIndices=changed_cases,rejectedCorruptions=rejected,
        secondsMean=sum(times)/len(times),secondsMax=max(times),strengthEvidence=False,
        noRefereeTruthOpened=True,defaultChanged=False,protocolSha256=sha(a.plan))
    out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
