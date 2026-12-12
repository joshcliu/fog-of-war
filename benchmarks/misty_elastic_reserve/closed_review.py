"""Engine-free independent accounting for a terminal reserve diagnostic.

Does not import the experiment's analysis or load chess/native/search packages.
Remote per-turn checks supply legality evidence; this auditor independently
checks completeness, private-input alignment, timing and the selection arithmetic.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def reserve_usage(plan, out):
    """Separate the intended extra-work mechanism from timed-run divergence.

    These are descriptive checks, not changes to the registered gate. A
    candidate can avoid an emergency because earlier timed runs diverged;
    that does not establish that its current turn needed the smaller reserve.
    The 100ms margin is the protocol's existing elapsed tolerance.
    """
    totals = Counter()
    extended = []
    matched_rescues = []
    for index, spec in enumerate(plan['cases']):
        rows = {
            arm: [json.loads(line) for line in
                  (out/f'case-{index}-{arm}/turns.jsonl').read_text().splitlines()]
            for arm in ('parent', 'candidate')
        }
        for old, new in zip(rows['parent'], rows['candidate'], strict=True):
            assert old['ply'] == new['ply'] and old['digest'] == new['digest']
            report = new['idleBeliefBudget']
            old_limit = new['budgetSeconds'] - min(.15, .1*new['budgetSeconds']) - 1.
            used_extra_band = bool(report['extraSlices'] and
                                  new['beliefSeconds'] > old_limit + .1)
            searched = new['source'] in ('search', 'search_checkpoint')
            totals['candidateDecisions'] += 1
            totals['candidateIdleExtensions'] += bool(report['extraSlices'])
            totals['candidateUsedExtraBand'] += used_extra_band
            totals['candidateSearchedAfterExtraBand'] += used_extra_band and searched
            totals['candidateEmergencyAfterExtraBand'] += used_extra_band and new['source'] == 'emergency'
            detail = dict(case=spec['id'], ply=new['ply'], source=new['source'],
                          parentSource=old['source'], initialWorlds=report['initialWorlds'],
                          initialComplete=report['initialComplete'],
                          finalWorlds=new['currentWorlds'],
                          beliefSeconds=new['beliefSeconds'], parentBeliefLimitSeconds=old_limit,
                          probeWallSeconds=new['probeWallSeconds'],
                          budgetSeconds=new['budgetSeconds'], iterations=new['iterations'],
                          usedExtraBand=used_extra_band)
            if used_extra_band:
                extended.append(detail)
            if old['source'] == 'emergency' and searched:
                matched_rescues.append(detail)
    return dict(totals=dict(totals), extraBandEndpoints=extended,
                matchedRescueEndpoints=matched_rescues,
                changesRegisteredGate=False,
                interpretation='Crossing the old belief deadline by more than the existing100ms tolerance is evidence of using the added band, not proof of a causal rescue. Earlier timed-state divergence remains possible. A searched endpoint is not proof of a better move or retained truth.')


def verify(plan_path):
    plan=read(plan_path);out=ROOT/plan['output'];progress=read(out/'progress.json')
    assert progress['status']=='completed; diagnostic only'
    assert read(out/'protocol.json')==plan
    for name,digest in plan['hashes'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    labels=['contracts','parity-0-parent','parity-0-candidate','parity-1-candidate','parity-1-parent']
    for i in range(len(plan['cases'])):
        labels.extend(f'case-{i}-{a}' for a in (['parent','candidate'] if i%2==0 else ['candidate','parent']))
    labels.append('analysis')
    assert [a['label'] for a in progress['attempts']]==labels
    for a in progress['attempts']:
        assert a['status']=='completed' and a['returncode']==0
        assert a['peakProcessTreeRssBytes']<6*1024**3
        execution=read(out/a['label']/'execution.json')
        for key in ('returncode','elapsedSeconds','peakProcessTreeRssBytes'):
            assert a[key]==execution[key]
    assert read(out/'contracts/result.json')['passed']
    assert read(out/'preflight.json')['healthyParityPairs']==2
    for i in range(2):
        a,b=[read(out/f'parity-{i}-{arm}/result.json') for arm in ('parent','candidate')]
        assert a['before']==b['before'] and a['fingerprint']==b['fingerprint']
    rescues=[];regressions=[];totals=Counter();decisions=Counter();cases=[]
    for index,spec in enumerate(plan['cases']):
        feature=read(ROOT/spec['feature'])
        assert feature['privateInputsOnly'] and feature['color']==spec['color']
        side=spec['color']=='white'
        expected=[p for p in range(len(feature['observations'])) if (p%2==0)==side]
        assert len(expected)<=48
        rows={}
        counts={}
        for arm in ('parent','candidate'):
            folder=out/f'case-{index}-{arm}'
            summary=read(folder/'result.json')
            assert summary['passed'] and summary['id']==spec['id'] and summary['arm']==arm
            assert summary['seed']==spec['seed'] and summary['privateInputsOnly']
            assert not summary['strengthEvidence'] and summary['newGames']==0
            r=[json.loads(l) for l in (folder/'turns.jsonl').read_text().splitlines()]
            assert [v['ply'] for v in r]==expected
            assert len(r)==summary['decisions']
            counts[arm]=Counter(x['source'] for x in r)
            assert counts[arm]['emergency']==summary['emergencies']
            assert sum(x['currentWorlds']==0 for x in r)==summary['emptyCurrent']
            assert sum(x['currentWorlds']==0 and x['enumerationComplete'] for x in r)==summary['completeEmpty']
            for row in r:
                assert row['recordedMoveNotFollowed']
                assert row['inputClockSeconds']==feature['clocks'][str(row['ply'])]
                clock=row['inputClockSeconds'];increment=feature['increment']
                budget=min(max(0.,clock-min(.25,.1*clock)),
                           min(5.,.8*increment+max(0.,clock-10.)/50.))
                assert abs(row['budgetSeconds']-budget)<1e-9
                assert row['snapshot']['endpoint']==row['endpoint']==row['ply']
                assert row['snapshot']['digest']==row['digest']
                assert row['snapshot']['size']==row['currentWorlds']
                assert math.isfinite(row['probeWallSeconds']) and row['probeWallSeconds']>=0
                assert row['probeWallSeconds']<=row['budgetSeconds']+.1
                expected_reserve=1. if arm=='parent' else .35
                assert row['idleBeliefBudget']['searchReserveSeconds']==expected_reserve
                if arm=='candidate':
                    assert row['elasticReserve']==dict(enabled=True,searchReserveSeconds=.35,totalTurnBudgetUnchanged=True)
                else:
                    assert 'elasticReserve' not in row
                assert row['uci']['hardKills']==row['uci']['restarts']==0
                if row['source'] in ('search','search_checkpoint'):
                    assert row['currentWorlds']>0 and row['iterations']>0
                    guard=row['kingGuard']
                    assert guard['completed'] and guard['output']==row['move']
                    assert guard['endpoint']==row['endpoint'] and guard['digest']==row['digest']
                for guard in row['guards']:
                    assert guard['completed'] or guard['input']==guard['output']
            totals[arm]+=counts[arm]['emergency'];decisions[arm]+=len(r);rows[arm]=r
        for old,new in zip(rows['parent'],rows['candidate'],strict=True):
            assert old['ply']==new['ply'] and old['digest']==new['digest']
            assert old['budgetSeconds']==new['budgetSeconds']
            if old['source']=='emergency' and new['source'] in ('search','search_checkpoint'):
                rescues.append(dict(case=spec['id'],ply=old['ply'],worlds=new['currentWorlds'],
                    iterations=new['iterations'],source=new['source'],parentComplete=old['enumerationComplete'],
                    candidateMove=new['move'],parentMove=old['move']))
            elif old['source'] in ('search','search_checkpoint') and new['source']=='emergency':
                regressions.append(dict(case=spec['id'],ply=old['ply']))
        cases.append(dict(id=spec['id'],sources={a:dict(v) for a,v in counts.items()},decisions=len(expected)))
    result=read(out/'analysis/result.json');gate=read(out/'gate.json')
    assert result==gate
    assert result['rescues']==rescues and result['regressions']==regressions
    assert result['emergencies']==dict(totals) and result['cases']==len(cases)
    passed=len(rescues)>=4 and len({r['case'] for r in rescues})>=2 and totals['candidate']<=totals['parent']
    assert result['mechanismGatePassed']==passed==progress['mechanismGatePassed']
    assert not result['strengthEvidence'] and not result['automaticGameLaunch'] and not result['defaultChanged']
    return dict(passed=True,pins=len(plan['hashes']),processes=len(labels),cases=cases,
        decisions=dict(decisions),emergencies=dict(totals),rescues=rescues,regressions=regressions,
        mechanismGatePassed=passed,strengthEvidence=False,newGames=0,defaultChanged=False,
        reserveUsage=reserve_usage(plan,out),
        scope='Independent complete accounting,private-clock alignment,retained-policy fields and selection arithmetic. Remote source checks supply legal-move/current-root observation assertions; no local engine was run.')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=verify(a.plan)
    with a.output.open('x') as f:f.write(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('cases','rescues','regressions')}))
