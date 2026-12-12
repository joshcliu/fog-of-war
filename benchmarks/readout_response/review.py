"""Passive closed-record audit with an independent current-value traversal."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);out=ROOT/plan['output']
    assert not read(out/'terminal.json')['failed'] and read(out/'gate.json')['passed']
    assert read(out/'contracts/result.json')['passed'] and read(out/'startup-check.json')['passed']
    assert read(out/'inputs-before.json')==read(out/'inputs-after.json')
    for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
    pins=read(out/'inputs-before.json');local=0
    for name,digest in pins.items():
        if (ROOT/name).is_file():assert sha(ROOT/name)==digest,name;local+=1
    assert read(out/'protocol.json')==plan
    rows=[];maximum_error=0.
    for i,case in enumerate(plan['cases']):
        parent=out/f'case-{i:02d}-parent';observed=out/f'case-{i:02d}-observed'
        assert read(parent/'fixed.json')==read(observed/'fixed.json')
        assert read(parent/'private.json')==read(observed/'private.json')
        fixed=read(observed/'fixed.json');analysis=read(observed/'analysis.json')
        assert analysis['passed'] and analysis['fingerprintBefore']==analysis['fingerprintAfter']
        tree=read(observed/'tree.json');matrix=read(observed/'matrix.json')
        nodes={int(k):v for k,v in tree['nodes'].items()};roots=tree['roots'];side=tree['perspective']
        mapping=matrix['actionNames'];native=[dict(r) for r in matrix['children']]
        assert roots and len(roots)==len(matrix['weights'])==len(native)==len(fixed['roots'])
        root_infos={nodes[r]['info'] for r in roots};assert len(root_infos)==1
        root_info=next(iter(root_infos))
        # Postorder scalar expectation without the finite-game solver module.
        memo={}
        def value(nid):
            if nid in memo:return memo[nid]
            node=nodes[nid]
            if node['children']:
                assert len(node['probabilities'])==len(node['children'])==len(node['keys'])
                assert math.isclose(sum(node['probabilities']),1.,abs_tol=1e-10)
                result=math.fsum(p*value(c) for p,c in zip(node['probabilities'],node['children'],strict=True))
            else:result=node['whiteValue']
            assert math.isfinite(result);memo[nid]=result;return result
        independent=[]
        for j,r in enumerate(roots):
            node=nodes[r];assert node['owner']==side and node['info']==root_info
            assert {mapping[str(k)]:p for k,p in zip(node['keys'],node['probabilities'],strict=True)}==fixed['policy']
            vals={k:value(c)*(1 if side else -1) for k,c in zip(node['keys'],node['children'],strict=True)}
            assert set(vals)==set(native[j])
            for k,v in vals.items():maximum_error=max(maximum_error,abs(v-native[j][k]))
            independent.append(vals)
        tables={}
        for name,weights in [('uniform',[1.]*len(roots)),('lastPassWeights',tree['weights'])]:
            table=analysis[name];mass=math.fsum(weights)
            if mass==0:
                assert not table['available'];tables[name]=dict(available=False);continue
            assert table['available']
            choices={}
            for key,action in mapping.items():
                expected=math.fsum(w*r[int(key)] for w,r in zip(weights,independent,strict=True))/mass
                reported=table['values'][key];maximum_error=max(maximum_error,abs(expected-reported['current']))
                assert reported['opponentBestResponse']<=expected+1e-9
                assert math.isclose(reported['responsePenalty'],expected-reported['opponentBestResponse'],abs_tol=1e-9)
                choices[action]=reported
            best_current=max(choices,key=lambda k:choices[k]['current'])
            best_robust=max(choices,key=lambda k:choices[k]['opponentBestResponse'])
            policy_top=max(fixed['policy'],key=fixed['policy'].get)
            top=choices[policy_top]
            tables[name]=dict(available=True,bestCurrent=best_current,bestRobust=best_robust,
                policyTop=policy_top,policyTopValues=top,finiteGap=table['finiteNashGap'],
                policyResponsePenalty=table['currentPolicyValue']-table['currentPolicyAgainstBestResponse'],
                pureTopRobustRegret=choices[best_robust]['opponentBestResponse']-top['opponentBestResponse'],
                bestCurrentResponsePenalty=choices[best_current]['responsePenalty'],
                maximumActionResponsePenalty=max(r['responsePenalty'] for r in choices.values()),actions=choices)
        turn=read(observed/'observed-turn.json')['row']
        rows.append(dict(index=i,game=case['id'],ply=case['ply'],side=case['side'],move=fixed['move'],
            rootWorlds=len(roots),treeNodes=len(nodes),beliefWorlds=turn['currentWorlds'],
            historicalBest=max(fixed['values'],key=fixed['values'].get),historical=fixed['values'],
            tables=tables,decisionSeconds=turn['decisionSeconds'],analysisSeconds=analysis['analysisSeconds']))
        for folder in (parent,observed):
            assert read(folder/'execution.json')['returncode']==0
            assert read(folder/'result.json')['passed']
    assert maximum_error<1e-9,maximum_error
    uniform=[r['tables']['uniform'] for r in rows]
    summary=dict(cases=len(rows),historicalVsCurrentBestDifferences=sum(r['historicalBest']!=r['tables']['uniform']['bestCurrent'] for r in rows),
        currentVsResponseBestDifferences=sum(t['bestCurrent']!=t['bestRobust'] for t in uniform),
        uniformGapRange=[min(t['finiteGap'] for t in uniform),max(t['finiteGap'] for t in uniform)],
        medianUniformGap=statistics.median(t['finiteGap'] for t in uniform),
        maxPureTopRobustRegret=max(t['pureTopRobustRegret'] for t in uniform),
        maxActionResponsePenalty=max(t['maximumActionResponsePenalty'] for t in uniform))
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),plan=str(a.plan),
        sourcePins=len(plan['hashes']),runtimePins=len(pins),locallyVerifiedPins=local,
        observerParity=True,independentCurrentValueOracle=True,maxCurrentValueError=maximum_error,
        bestResponseWitnessRecomputedIndependently=False,summary=summary,cases=rows,
        strengthEvidence=False,automaticGames=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
