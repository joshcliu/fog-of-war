"""Passive audit of fetched qualification evidence; never launches a bot."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];terminal=read(out/'terminal.json')
    assert terminal['completed'] and terminal['provenancePassed']
    assert read(out/'protocol.json')==plan
    before=read(out/'inputs-before.json');after=read(out/'inputs-after.json');assert before==after
    for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest
    for name,digest in plan['remoteHashes'].items():assert sha(ROOT/name)==digest
    built=read(out/'build-manifest.json');assert built['hashes']==read(out/'build-after.json')
    assert built['protocolSha256']==sha(a.plan)
    for arm in ('parent','candidate'):
        expected=next(h for p,h in built['hashes'].items() if p.endswith('.so') and '/'+arm+'/native/' in p)
        assert read(out/('fingerprint-'+arm)/'identity.json')['sha256']==expected
    fingerprint=[read(out/('fingerprint-'+arm)/'result.json') for arm in ('frozen','parent','candidate')]
    assert fingerprint[0]==fingerprint[1]==fingerprint[2]
    contracts=read(out/'contracts/result.json');assert contracts['passed'] and len(contracts['roles'])==2
    for r in contracts['roles']:
        assert r['legacyRngParity']==400 and r['rejected']==6
        assert r['scopeRestored'] and r['unrestrictedProposalReached'] and r['solverStatsUnchanged']
        assert sum(r['counts'].values())==20000
        for key,p in [('10',.1),('20',.3),('30',.6)]:assert abs(r['counts'][key]/20000-p)<.015
    conversion=read(out/'conversion.json');assert conversion['passed'] and conversion['privateCases']==8
    for r in conversion['reports']:
        model=next(m for m in plan['models'] if m['seed']==r['seed'])
        assert r['checkpointSha256']==model['sha256']
        assert sha(out/f"current-{r['seed']}.json")==r['convertedSha256']
        assert r['maxProbabilityError']<=1e-5 and r['maxPermutationError']<=1e-6
        values=sorted(r['cpuSeconds']);position=.95*(len(values)-1);low=int(position)
        q=values[low]+(values[low+1]-values[low])*(position-low)
        assert len(values)==320 and abs(q-r['p95Seconds'])<1e-12 and q<=.020
    inventory=read(ROOT/'results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json')
    used={g['group'] for g in inventory['games'] if g['teachers']}
    selected={};results=[];available=changed=active=policies=0
    for i,case in enumerate(plan['cases']):
        assert case['group'] not in used and case['group'] not in selected;selected[case['group']]=case['id']
        assert sha(ROOT/case['replay'])==case['sha256']
        private=read(out/(case['id']+'-private.json'));f=private['features']
        raw=read(ROOT/case['replay']);side=case['side'];ply=case['ply']
        assert f['side']==side and f['ply']==ply and f['view']==raw['frames'][ply][side]
        assert private['observations']==[x[side] for x in raw['frames'][:ply+1]]
        assert private['ownMoves']=={str(t):raw['frames'][t+1]['move'] for t in range(ply)
                                    if (t%2==0)==(side=='white')}
        assert set(f)=={'side','view','previousView','memory','ages','rights','ep','lastOwnMove','clock','ply','legal'}
        rows={arm:read(out/f'case-{i}-{arm}/result.json') for arm in ('parent','off','uniform','learned')}
        assert len({r['available'] for r in rows.values()})==1
        counts={k:r.get('proposalCalls',0) for k,r in rows.items()}
        difference=False;policy_change=False
        if rows['parent']['available']:
            available+=1;assert rows['parent']['fixed']==rows['off']['fixed']
            for arm,r in rows.items():
                fixed=r['fixed'];assert fixed['move'] in f['legal']
                assert fixed['iterations']==plan['iterations'] and r['row']['source']=='search'
                assert not r['row']['error'] and not r['row']['searchInterrupted']
                assert r['row']['uci']['hardKills']==r['row']['uci']['restarts']==0
                assert r['decisionSeconds']<=r['row']['budgetSeconds']+.3
                assert set(r['prior'])==set(f['legal']) and all(p>0 and math.isfinite(p) for p in r['prior'].values())
                assert abs(sum(r['prior'].values())-1)<1e-6
                assert r['proposalCalls']==sum(t['proposed'] for t in r['trace'])
                if arm=='uniform':assert max(r['prior'].values())==min(r['prior'].values())
            difference=rows['uniform']['fixed']!=rows['learned']['fixed']
            policy_change=any(rows['uniform']['fixed'][k]!=rows['learned']['fixed'][k]
                              for k in ('move','policy','value','treeNodes'))
            changed+=difference;policies+=policy_change;active+=counts['learned']>0
        results.append(dict(index=i,available=rows['parent']['available'],proposalCalls=counts,changed=difference))
    gate=read(out/'gate.json');assert gate['cases']==results
    assert [gate[k] for k in ('availableCases','changedCases','activeCases')]==[available,changed,active]
    assert gate['passed']==(available>=6 and changed>=1 and active>=4)
    executions=[read(p) for p in out.glob('*/execution.json')]
    assert len(executions)==39 and all(r['ok'] and r['returncode']==0 and r['reason'] is None for r in executions)
    assert all(r['peakRssBytes']<=8*1024**3 for r in executions)
    result=dict(passed=True,completed=True,mechanismGatePassed=gate['passed'],sourcePins=len(plan['hashes']),
        remotePins=len(before),executions=len(executions),availableCases=available,activeCases=active,
        changedFixedSearchCases=changed,changedPolicyValueMoveOrTreeCases=policies,
        modelsConverted=2,defaultOffParity=True,strengthEvidence=False,defaultChanged=False)
    with a.output.open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
