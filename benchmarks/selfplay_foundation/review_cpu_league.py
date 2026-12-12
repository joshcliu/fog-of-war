"""Passive full-cohort audit and private-perspective terminal loss classification."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import numpy as np
from referee import FowBoard
from benchmarks.selfplay_foundation.audit_league import audit_collection,audit_rules
from benchmarks.selfplay_foundation.audit_training import loss_evidence

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--remote-status',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();assert not a.output.exists();plan=read(a.plan);out=ROOT/plan['output'];gate=read(out/'gate.json')
    status=read(a.remote_status);stage=plan['stages'][-1]
    job=next(j for j in status['jobs'] if j['id']==stage['id'])
    assert job['status']=='completed' and job['exitCode']==0 and job['processPresent'] is False
    assert 0<=(datetime.now(timezone.utc)-datetime.fromisoformat(status['checkedAt'])).total_seconds()<=300
    assert job['command'][-len(stage['command']):]==stage['command']
    assert job['cpuAffinity']==plan['resources']['cpuAffinity'] and job['addressSpaceLimitGiB']==plan['resources']['addressSpaceGiB']
    assert read(out/'protocol.json')==plan and gate['passed'] and gate['pipelineOnly']
    assert read(out/'stages/evaluate/gate.json')==gate
    assert read(out/'stages/evaluate/contracts.json')['returncode']==0
    assert sha(out/'stages/evaluate/environment.txt')==plan['runtime']['freezeSha256']
    for path,h in plan['hashes'].items():assert sha(ROOT/path)==h,path
    finals={r['id']:r['final'] for r in gate['runs']};evidence={};groups=[];rules={};neural={};total=0;decisions=0
    def remember(path):evidence[str(Path(path).relative_to(ROOT))]=sha(path)
    for run in plan['runs']:
        review=read(ROOT/f"results/selfplay-cpu-league-{run['id']}-completion-review-2026-11-11.json")
        assert review['passed'] and review['final']==finals[run['id']]
        assert sha(ROOT/review['final']['path'])==review['final']['sha256']
        rules[run['id']]={}
        for opponent in plan['evaluation']['rules']:
            name=run['id']+'-'+opponent['style'];path=out/'evaluation'/(name+'.json');r=read(path)
            assert r['modelDigest']==finals[run['id']]['stateDigest']
            assert [(g['seed'],g['candidateWhite']) for g in r['games']]==[(s,c) for s in opponent['seeds'] for c in (True,False)]
            audit=audit_rules(r);assert audit==read(out/'evaluation'/(name+'-audit.json'))
            total+=audit['games'];decisions+=audit['privateDecisions'];remember(path)
            rules[run['id']][opponent['style']]={k:r[k] for k in ('points','gameCount','pairedPoints')}
            counts=Counter();examples=[]
            for game in r['games']:
                if game['candidatePoints']!=0 or game['terminal'][1]!='King capturable':continue
                b=FowBoard()
                for uci in game['moves'][:-1]:b.push_uci(uci)
                side=game['candidateWhite'];move=chess.Move.from_uci(game['moves'][-1]);after=b.copy(stack=False);after.push(move)
                assert b.turn==side
                loss=loss_evidence(b,move,after,side)
                counts['kingCapturableLosses']+=1
                counts['visibleTerminalAttacker']+=bool(loss['captorVisibleBeforeDecision'])
                counts['certifiedTerminalDanger']+=bool(loss['attackCertifiedByPrivateViewAfterOwnMove'])
                counts['noTrueSafeAlternative']+=not bool(loss['postDecisionTruthKingSafeAlternatives'])
                if len(examples)<2:examples.append(dict(seed=game['seed'],side=side,ply=len(game['moves'])-1,**loss))
            groups.append(dict(id=name,points=r['points'],games=r['gameCount'],lossAudit=dict(counts),examples=examples))
    for spec in plan['evaluation']['neural']:
        candidate=finals[spec['candidate']];opponent=finals[spec['opponent']] if isinstance(spec['opponent'],str) else spec['opponent']
        assert sha(ROOT/opponent['path'])==opponent['sha256'];points=[]
        for block,offset in enumerate(range(0,len(spec['seeds']),64)):
            folder=out/'evaluation'/(spec['id']+f'-block-{block}')
            request=read(folder/'request.json');seeds=spec['seeds'][offset:offset+64]
            assert request==[dict(seed=s,learnerWhite=i%2==0,opponent='opponent') for i,s in enumerate(seeds)]
            r=read(folder/'collection.json');audit=audit_collection(r,request,candidate['stateDigest'],{'opponent':opponent['stateDigest']})
            assert audit==read(folder/'audit.json');total+=audit['games'];decisions+=audit['privateDecisions']
            points.extend(g['learnerPoints'] for g in r['games']);remember(folder/'collection.json');remember(folder/'request.json')
        paired=[(points[i]+points[i+1])/2 for i in range(0,len(points),2)]
        values=np.asarray(paired);rng=np.random.default_rng(spec['bootstrapSeed'])
        interval=np.quantile(values[rng.integers(len(values),size=(10000,len(values)))].mean(axis=1),[.025,.975]).tolist()
        summary=dict(id=spec['id'],points=sum(points),games=len(points),pairedPoints=paired,pointRate=float(np.mean(paired)),
            paired95PercentileInterval=interval,candidateSha256=candidate['sha256'],opponentSha256=opponent['sha256'],diagnosticOnly=True)
        assert summary==read(out/'evaluation'/(spec['id']+'-summary.json'))
        neural[spec['id']]=summary;groups.append({k:v for k,v in summary.items() if k!='pairedPoints'})
    comparisons=[]
    for f in plan['evaluation']['families']:
        head=neural[f['headToHead']]
        delta={style:(rules[f['league']][style]['points']-r['points'])/r['gameCount'] for style,r in rules[f['current']].items()}
        comparisons.append(dict(family=f['id'],leagueHeadToHead=head['pointRate'],rulePointRateDifference=delta,headToHeadInterval=head['paired95PercentileInterval']))
    assert comparisons==gate['comparisons'] and total==gate['evaluationGames']==plan['evaluation']['expectedGames']
    limits=plan['evaluation']['diagnosticGate']
    signal=all(r['leagueHeadToHead']>=limits['minEachFamilyHeadToHead'] for r in comparisons) and np.mean([r['leagueHeadToHead'] for r in comparisons])>=limits['minMeanHeadToHead'] and all(v>=-limits['maxRuleRegression'] for r in comparisons for v in r['rulePointRateDifference'].values())
    assert bool(signal)==gate['diagnosticSignalPassed']
    remember(out/'gate.json');remember(out/'protocol.json')
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),planSha256=sha(a.plan),reviewerSha256=sha(__file__),
        sourcePinsVerified=len(plan['hashes']),games=total,privateDecisions=decisions,groups=groups,comparisons=comparisons,
        diagnosticSignalPassed=bool(signal),evidenceHashes=evidence,policyCalls=0,engineCalls=0,strengthEvidence=False,
        defaultChanged=False,limitations='Passive replay validates recorded private inputs and outcomes; no model replay. Unclocked rules/neural games are not arena/search-opponent strength. Only two independent warm starts.')
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('groups','evidenceHashes')},indent=2))


if __name__=='__main__':main()
