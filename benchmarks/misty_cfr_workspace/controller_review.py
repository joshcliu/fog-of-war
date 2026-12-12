"""Passive independent completion review; does not call either chess engine."""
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
    state=read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert state['status']=='completed' and state['returncode']==0 and state['planSha256']==sha(a.plan)
    assert state['runnerSha256']==sha(ROOT/plan['runner'])
    assert plan['registeredAt']<state['startedAt']<state['finishedAt']
    progress=read(out/'progress.json');assert progress['status']=='completed' and progress['active'] is None
    expected=[]
    for i in range(8):expected += [f'case-{i}-'+m for m in (('parent','off','on') if i%2==0 else ('parent','on','off'))]
    for i in (0,1):expected += [f'case-{i}-'+m for m in ('one','checkpoint-cancel','root-cancel')]
    for i in range(8):expected += [f'case-{i}-'+m for m in (('timed-off','timed-on') if i%2==0 else ('timed-on','timed-off'))]
    assert [r['id'] for r in progress['attempts']]==expected
    for row in progress['attempts']:
        assert row['status']=='completed' and row['returncode']==0 and row['error'] is None
        assert row['peakRssBytes']<6*2**30
    log=(ROOT/'results/local-jobs'/plan['id']/'run.log').read_text()
    assert 'Acquired compute slot: '+plan['id'] in log and 'Released compute slot: '+plan['id'] in log
    for path,h in gate['results'].items():assert sha(out/path)==h
    rows={};decisions=0
    for label in expected:
        folder=out/label;r=read(folder/'result.json');assert r['passed'] and r['privateInputsOnly'] and not r['strengthEvidence']
        mode=label.split('-',2)[2];index=int(label.split('-')[1]);assert r['mode']==mode and r['seed']==plan['privateSeed']+index
        identity=read(folder/'identity.json');assert len(identity)==4
        native=(ROOT/(plan['parentNative'] if mode=='parent' else plan['candidateNative'])).resolve()
        assert any(p.endswith('.so') and Path(p).is_relative_to(native) for p in identity)
        for path,h in identity.items():assert sha(path)==h==plan['hashes'][str(Path(path).relative_to(ROOT))]
        raw=read(folder/'decisions.json');assert len(raw)==(2 if mode in ('parent','off','on') else 1)
        decisions+=len(raw)
        for turn,d in enumerate(raw):
            assert d['decisionSeconds']<=d['budgetSeconds']+.1 and d['treeNodes']<=8192 and len(d['roots'])<=32
            assert d['uci']['restarts']==d['uci']['hardKills']==0
            assert d['enumerationComplete'] and not d['truncated']
            if mode=='root-cancel':
                assert d['source']=='emergency' and d['iterations']==0 and not d['completedPolicyRetained']
            else:
                m=r['measures'][turn];assert m['calls']>0 and m['maximumPassSeconds']<=plan['maximumPassSeconds']
                assert m['iterations']==d['iterations'] and m['decisionSeconds']==d['decisionSeconds']
                assert r['fingerprints'][turn]['move']==d['move']
        rows[label]=r
    paired=[]
    for i in range(8):
        parent,off,on=[rows[f'case-{i}-{m}'] for m in ('parent','off','on')]
        assert parent['fingerprints']==off['fingerprints']==on['fingerprints']
        for turn,(x,y) in enumerate(zip(off['measures'],on['measures'])):
            assert x['calls']==y['calls'] and x['iterations']==y['iterations']==plan['iterations']
            paired.append(dict(index=i,turn=turn,passSpeedup=x['passSeconds']/y['passSeconds'],
                               turnSpeedup=x['decisionSeconds']/y['decisionSeconds']))
    assert paired==gate['pairedTurns']
    for i in (0,1):
        assert rows[f'case-{i}-one']['fingerprints']==rows[f'case-{i}-checkpoint-cancel']['fingerprints']
        raw=read(out/f'case-{i}-checkpoint-cancel/decisions.json')[0]
        assert raw['searchInterrupted'] and raw['completedPolicyRetained'] and raw['iterations']==1
    speed=math.exp(statistics.mean(math.log(r['passSpeedup']) for r in paired))
    turn=statistics.median(r['turnSpeedup'] for r in paired)
    assert speed==gate['geometricPassSpeedup'] and turn==gate['medianTurnSpeedup']
    useful=speed>=plan['minimumPassSpeedup'] and turn>=plan['minimumMedianTurnSpeedup']
    assert useful==gate['passed'] and gate['integrityPassed'] and gate['fixedWorkExact']
    timed=[]
    for i,g in enumerate(gate['timedQueries']):
        off,on=[rows[f'case-{i}-{m}'] for m in ('timed-off','timed-on')]
        assert g['off']==off['measures'][0] and g['on']==on['measures'][0]
        same=off['fingerprints'][0]['move']==on['fingerprints'][0]['move'];assert g['moveChanged']==(not same)
        timed.append(dict(index=i,moveSame=same,iterationsSame=g['off']['iterations']==g['on']['iterations'],
                          nodesSame=g['off']['treeNodes']==g['on']['treeNodes'],
                          offSeconds=g['off']['decisionSeconds'],onSeconds=g['on']['decisionSeconds']))
    result=dict(passed=True,checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        planSha256=sha(a.plan),reviewerSha256=sha(__file__),sourcePinsVerified=len(plan['hashes']),
        processes=len(expected),decisions=decisions,fixedWorkTurns=16,defaultOffAndEnabledExact=True,
        cancellationChecks=2,geometricPassSpeedup=speed,medianTurnSpeedup=turn,
        usefulnessPassed=useful,timedQueries=timed,newGames=0,engineCalls=0,strengthEvidence=False,
        next='Preserve negative integrated speed result; no wire/strength games for this version.' if not useful else 'Separate wire safety may be registered.')
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
