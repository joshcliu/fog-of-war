"""Independent passive terminal-history and evidence audit; no bot calls."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_counterfactual_repair.checks import Node, exact_regrets


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def independent(tree):
    nodes={int(k):v for k,v in tree['nodes'].items()}
    infos={};pi={};full_count=partial_count=0
    cached=set();occurrences=[]
    root_infos={nodes[r]['info'] for r in tree['roots'] if nodes[r]['children']}
    def construct(nid,wr,br):
        nonlocal full_count,partial_count
        full_count+=1;partial_count+=int(wr>0)+int(br>0)
        if wr>0 or br>0:cached.add(nid)
        n=nodes[nid]
        if not n['children']:return Node(value=n['whiteValue'])
        infos[n['info']]=(n['owner'],n['keys'])
        pi[n['info']]=dict(zip(n['keys'],n['probabilities'],strict=True))
        if n['info'] in root_infos:occurrences.append(nid)
        return Node(owner=n['owner'],info=n['info'],children={k:construct(c,wr*p if n['owner'] else wr,br if n['owner'] else br*p)
            for k,c,p in zip(n['keys'],n['children'],n['probabilities'],strict=True)})
    roots=[construct(r,1. if tree['perspective'] else w,w if tree['perspective'] else 1.)
           for r,w in zip(tree['roots'],tree['weights'],strict=True)]
    # Separate terminal-history summation, not the probe's recursive deltas.
    regret=exact_regrets(roots,tree['weights'],tree['perspective'],pi,infos)
    memo={}
    def value(nid):
        if nid not in memo:
            n=nodes[nid]
            memo[nid]=(math.fsum(p*value(c) for p,c in zip(n['probabilities'],n['children'],strict=True))
                       if n['children'] else n['whiteValue'])
        return memo[nid]
    moments={i:{k:[0,0.,0.] for k in infos[i][1]} for i in root_infos}
    extra=0
    def fill(nid):
        nonlocal extra
        if nid in cached:return
        cached.add(nid);extra+=1
        n=nodes[nid]
        for p,c in zip(n['probabilities'],n['children'],strict=True):
            if p:fill(c)
    for nid in occurrences:
        n=nodes[nid];sign=1. if n['owner'] else -1.
        for k,c in zip(n['keys'],n['children'],strict=True):
            v=value(c);m=moments[n['info']][k]
            m[0]+=1;m[1]+=sign*v;m[2]+=v*v;fill(c)
    return regret,moments,dict(full=full_count,partial=partial_count,rootValueExtra=extra)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();assert not a.output.exists();plan=read(a.plan);out=ROOT/plan['output']
    state=read(ROOT/'results/local-jobs'/plan['id']/'state.json');progress=read(out/'progress.json');gate=read(out/'gate.json')
    assert state['status']=='completed' and state['returncode']==0 and state['planSha256']==sha(a.plan)
    assert state['runnerSha256']==sha(ROOT/plan['runner'])
    assert plan['registeredAt']<state['startedAt']<state['finishedAt']
    assert progress['status']=='completed' and progress['active'] is None
    assert [r['id'] for r in progress['attempts']]==['contracts']+[f'case-{i}' for i in range(8)]
    for r in progress['attempts']:
        assert r['status']=='completed' and r['returncode']==0 and r['error'] is None
        assert r['peakRssBytes']<6*2**30 and r['seconds']<plan['childSeconds']
    for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
    log=(ROOT/'results/local-jobs'/plan['id']/'run.log').read_text()
    assert 'Acquired compute slot: '+plan['id'] in log and 'Released compute slot: '+plan['id'] in log
    contracts=read(out/'contracts/result.json')
    assert contracts['passed'] and len(contracts['cases'])==36 and len(contracts['repeatedAndZeroWeights'])==4
    assert all(len(r['native'])==6 and all(c['passed'] for c in r['native']) for r in contracts['cases'])
    reviewed=[];evidence={}
    for i,ref in enumerate(plan['cases']):
        folder=out/f'case-{i}';r=read(folder/'result.json');tree=read(folder/'tree.json');decision=read(folder/'decision.json')
        assert r['passed'] and r['nativeOracle']['passed'] and r['privateHistoryOnly']
        assert r['seed']==plan['privateSeed']+i and r['iterations']==decision['iterations']
        assert sha(ROOT/ref['path'])==ref['sha256'] and not r['strengthEvidence']
        for path,h in read(folder/'identity.json').items():assert sha(ROOT/path)==h==plan['hashes'][path]
        assert decision['source'] in ('search','search_checkpoint')
        assert decision['decisionSeconds']<=decision['budgetSeconds']+.1
        assert decision['uci']['restarts']==decision['uci']['hardKills']==0
        regrets,moments,counts=independent(tree)
        errors=[]
        for info,values in regrets.items():
            for key,v in values.items():
                for name in ('fullRegrets','partialRegrets'):
                    errors.append(abs(v-r[name][str(info)][str(key)]))
        for info,actions in moments.items():
            for key,values in actions.items():
                for name in ('rootMoments','reconstructedRootMoments'):
                    errors.extend(abs(v-w) for v,w in zip(values,r[name][str(info)][str(key)],strict=True))
        assert max(errors,default=0.)<2e-9
        assert all(r['counts'][k]==v for k,v in counts.items())
        reduction=1.-(counts['partial']+counts['rootValueExtra'])/counts['full']
        assert reduction==r['visitReduction']==gate['cases'][i]['visitReduction']
        reviewed.append(dict(index=i,id=r['id'],nodes=len(tree['nodes']),visitReduction=reduction,
                             independentMaxError=max(errors,default=0.),counts=counts))
        for name in ('result.json','tree.json','decision.json','identity.json'):
            evidence[str((folder/name).relative_to(ROOT))]=sha(folder/name)
    useful=sum(r['visitReduction']>=plan['minimumVisitReduction'] for r in reviewed)>=plan['minimumUsefulCases']
    assert useful==gate['passed'] and gate['integrityPassed'] and not gate['candidateImplemented']
    assert statistics.median(r['visitReduction'] for r in reviewed)==gate['medianVisitReduction']
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),planSha256=sha(a.plan),reviewerSha256=sha(__file__),
        processes=9,sourcePins=len(plan['hashes']),analyticPasses=220,privateTrees=reviewed,
        usefulnessPassed=useful,medianVisitReduction=gate['medianVisitReduction'],evidenceHashes=evidence,
        newGames=0,engineCalls=0,nativeCandidateImplemented=False,strengthEvidence=False,
        next='Preserve failed feasibility gate; no native backend or games from this version.' if not useful else 'Separate native backend qualification remains.')
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('evidenceHashes','privateTrees')},indent=2))


if __name__=='__main__':main()
