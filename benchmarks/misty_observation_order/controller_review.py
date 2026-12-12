"""Recompute the completed controller gate without importing or running bots."""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();assert not a.output.exists()
    plan=read(a.plan);out=ROOT/plan['output'];gate=read(out/'gate.json')
    for path,h in plan['hashes'].items():assert sha(ROOT/path)==h,path
    job=read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert job['status']=='completed' and job['returncode']==0
    assert job['planSha256']==sha(a.plan) and job['runnerSha256']==sha(ROOT/plan['runner'])
    assert plan['registeredAt']<job['startedAt']<job['finishedAt']
    progress=read(out/'progress.json');assert progress['status']=='completed' and progress['active'] is None
    expected=[f'fixed-{i}-0-{m}' for i in range(len(plan['fixedCases'])) for m in ('parent','off','on')]
    expected += [f'fixed-{i}-0-{m}' for i in (0,1) for m in ('one','checkpoint-cancel','root-cancel')]
    for i in range(len(plan['timedCases'])):
        for repeat in range(plan['timedRepeats']):
            expected += [f'timed-{i}-{repeat}-{m}' for m in (('off','on') if (i+repeat)%2==0 else ('on','off'))]
    assert [r['id'] for r in progress['attempts']]==expected
    for r in progress['attempts']:
        assert r['status']=='completed' and r['returncode']==0 and r['error'] is None and r['peakRssBytes']<6*2**30
    log=(ROOT/'results/local-jobs'/plan['id']/'run.log').read_text()
    assert 'Acquired compute slot: '+plan['id'] in log and 'Released compute slot: '+plan['id'] in log
    for path,h in gate['results'].items():assert sha(out/path)==h
    rows={}
    for label in expected:
        folder=out/label;r=read(folder/'result.json');raw=read(folder/'decision.json');identity=read(folder/'identity.json')
        assert r['passed'] and r['privateInputsOnly'] and not r['strengthEvidence'] and r['newGames']==0
        assert r['seed']==plan['privateSeed']+r['index']+r['repeat']*100+(1000 if r['kind']=='timed' else 0)
        native=(ROOT/plan['parentNative' if r['mode']=='parent' else 'candidateNative']).resolve()
        assert any(p.endswith('.so') and Path(p).is_relative_to(native) for p in identity)
        for path,h in identity.items():assert sha(path)==h==plan['hashes'][str(Path(path).relative_to(ROOT))]
        assert r['fingerprint']['move']==raw['move'] and r['fingerprint']['source']==raw['source']
        assert r['workUnits']==sum(s['steps'] for s in raw['slices']) and r['beliefSeconds']==raw['beliefSeconds']
        assert r['currentWorlds']==raw['currentWorlds'] and r['emergency']==(raw['source']=='emergency')
        assert raw['decisionSeconds']<=raw['budgetSeconds']+.1 and raw['treeNodes']<=8192 and len(raw['roots'])<=32
        assert raw['uci']['restarts']==raw['uci']['hardKills']==0
        assert raw['error'] is None or raw['searchInterrupted']
        assert raw['digest']==r['before']['digest'] and raw['endpoint']==r['before']['endpoint']
        rows[label]=r
    for i in range(len(plan['fixedCases'])):
        parent,off,on=[rows[f'fixed-{i}-0-{m}'] for m in ('parent','off','on')]
        assert parent['before']==off['before']==on['before']
        assert parent['fingerprint']==off['fingerprint']==on['fingerprint']
    for i in (0,1):
        one=rows[f'fixed-{i}-0-one'];cancel=rows[f'fixed-{i}-0-checkpoint-cancel']
        for key in ('move','roots','iterations','treeNodes','policy','actionValues','rng','snapshot','risk'):
            assert one['fingerprint'][key]==cancel['fingerprint'][key]
        raw=read(out/f'fixed-{i}-0-checkpoint-cancel/decision.json')
        assert raw['searchInterrupted'] and raw['completedPolicyRetained'] and raw['iterations']==1
        raw=read(out/f'fixed-{i}-0-root-cancel/decision.json')
        assert raw['source']=='emergency' and not raw['iterations'] and not raw['completedPolicyRetained']
    pairs=[]
    for i in range(len(plan['timedCases'])):
        for repeat in range(plan['timedRepeats']):
            off,on=[rows[f'timed-{i}-{repeat}-{m}'] for m in ('off','on')]
            assert off['before']==on['before']
            eligible=min(off['workUnits'],on['workUnits'])>=plan['minimumTimedWork']
            ratio=(on['workUnits']/on['beliefSeconds'])/(off['workUnits']/off['beliefSeconds']) if eligible else None
            pairs.append(dict(index=i,repeat=repeat,eligible=eligible,workRateRatio=ratio,
                offWork=off['workUnits'],onWork=on['workUnits'],offBeliefSeconds=off['beliefSeconds'],onBeliefSeconds=on['beliefSeconds'],
                offEmergency=off['emergency'],onEmergency=on['emergency'],offWorlds=off['currentWorlds'],onWorlds=on['currentWorlds']))
    assert pairs==gate['timedPairs'];eligible=[r for r in pairs if r['eligible']]
    speed=math.exp(statistics.mean(math.log(r['workRateRatio']) for r in eligible)) if eligible else None
    availability=all(not(r['offWorlds']>0 and r['onWorlds']==0) for r in pairs)
    useful=len(eligible)>=plan['minimumEligiblePairs'] and speed>=plan['minimumWorkRateSpeedup'] and availability
    assert speed==gate['geometricWorkRateSpeedup'] and availability==gate['noAvailabilityRegression'] and useful==gate['passed']
    assert not any(gate[k] for k in ('newGames','strengthEvidence','linuxValidated','defaultChanged'))
    result=dict(passed=True,checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        protocolSha256=sha(a.plan),reviewerSha256=sha(__file__),sourcePinsVerified=len(plan['hashes']),
        processes=len(expected),fixedCases=len(plan['fixedCases']),cancellationPairs=2,
        timedPairs=pairs,geometricWorkRateSpeedup=speed,gatePassed=useful,engineCalls=0,
        strengthEvidence=False,defaultChanged=False)
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
