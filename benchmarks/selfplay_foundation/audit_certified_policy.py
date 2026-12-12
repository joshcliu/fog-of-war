"""Independent fixed-model replay plus physical-coordinate certificate audit."""
import argparse
import copy
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.selfplay_foundation.certified_policy_pilot import read,sha


def main():
    import numpy as np
    import torch
    import chess
    from referee import observation
    from research.selfplay.bot import load
    from research.selfplay.certified_policy import CertifiedPolicy
    from research.selfplay.private_tactics import certify
    from research.selfplay.model import Policy
    from research.selfplay.environment import Environment
    from research.selfplay.private import pad_actions
    from research.selfplay.evaluation import rule_choice
    from research.selfplay.league import allocate
    from research.selfplay.episodes import state_digest
    from benchmarks.selfplay_foundation.audit_league import audit_collection,audit_rules
    from benchmarks.selfplay_foundation.replay_neural_batch import replay_neural_batch
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    plan=read(a.plan);folder=ROOT/plan['output'];gate=read(folder/'gate.json')
    job=read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert job['status']=='completed' and job['returncode']==0
    assert gate['passed'] and gate['executionComplete'] and gate['planSha256']==sha(a.plan)
    assert read(folder/'protocol.json')==plan and sha(folder/'environment.txt')==plan['runtime']['freezeSha256']
    for p,h in plan['hashes'].items():assert sha(ROOT/p)==h,p
    torch.set_num_threads(1);started=time.monotonic();base=load(ROOT/plan['parent']['path'])
    models={'control':CertifiedPolicy.from_base(base,False),'certified':CertifiedPolicy.from_base(base,True),'warm':load(ROOT/plan['warm']['path'])}
    identities={k:state_digest(m) for k,m in models.items()};assert identities==gate['modelIdentities']==read(folder/'model-identities.json')
    counts=Counter();maximum_error=0.;group_certificates={};evidence={};neural={};rules={}
    singleton_differences=[];max_probability_difference=0.

    @torch.no_grad()
    def replay_game(game,candidate,opponent,style,local,batch_reference=None):
        nonlocal maximum_error,max_probability_difference
        side=game['candidateWhite'] if style else game['learnerWhite'];seed=game['seed'];env=Environment()
        states={side:candidate.initial_state(1)}
        if opponent is not None:states[not side]=opponent.initial_state(1)
        rngs={side:np.random.default_rng(np.random.SeedSequence([seed,int(side),0])),not side:np.random.default_rng(np.random.SeedSequence([seed,int(side),1]))}
        rows=iter(game['candidateDecisions'] if style else game['learnerDecisions'])
        for ply,move in enumerate(game['moves']):
            encoded={}
            for player,model in [(side,candidate)]+([] if opponent is None else [(not side,opponent)]):
                states[player],encoded[player]=model.observe(torch.tensor(env.events[player].features[None]),states[player])
            player=env.side_to_move;event=env.events[player]
            if style and player!=side:
                choice=rule_choice(event,rngs[player],style)
            else:
                model=candidate if player==side else opponent
                actions,mask=map(torch.tensor,pad_actions([event]));logits,value=model.decision(states[player],encoded[player],actions,mask)
                if isinstance(model,CertifiedPolicy):
                    raw,raw_value=Policy.decision(model,states[player],encoded[player][:,:,:32],actions,mask)
                    # Oracle receives the true board only AFTER model inference.
                    view=observation(env._board,player)
                    certificates=[certify(view,player,u,event.moves) for u in event.moves]
                    flags=[c.certified_loss for c in certificates]
                    expected=[f and not all(flags) and bool(model.certificate_enabled) for f in flags]
                    assert torch.isneginf(logits[0]).tolist()==expected,(seed,ply,'canonical mask mismatch')
                    keep=torch.isfinite(logits);assert torch.equal(logits[keep],raw[keep]) and torch.equal(value,raw_value)
                    for cert in certificates:
                        after=env._board.copy(stack=False);after.push(chess.Move.from_uci(cert.move))
                        actual={chess.square_name(s) for s in after.attackers(not player,after.king(player))}
                        assert set(cert.attackers)<=actual,(seed,ply,'false certificate')
                        local['certifiedActions']+=cert.certified_loss;local['actions']+=1
                    local['maskedDecisions']+=any(expected);local['allActionsCertified']+=all(flags)
                    local['removedPolicyMass']+=float(raw.softmax(-1)[0,torch.tensor(expected)].sum())
                lp=logits.log_softmax(-1)[0].numpy()
                probs=(logits.softmax(-1)[0].numpy() if style else np.exp(lp)).astype(np.float64);probs/=probs.sum()
                rng_before=copy.deepcopy(rngs[player])
                choice=int(rngs[player].choice(len(event.moves),p=probs))
                if batch_reference is not None:
                    reference=batch_reference[(seed,ply)]
                    difference=float(np.max(np.abs(reference['probabilities']-probs)))
                    max_probability_difference=max(max_probability_difference,difference)
                    assert difference<=1e-5,(seed,ply,'large singleton probability drift',difference)
                    assert abs(float(value[0])-reference['value'])<=3e-4
                    if event.moves[choice]!=move:
                        assert event.moves[reference['choice']]==move
                        singleton_differences.append(dict(seed=seed,ply=ply,recorded=move,
                            singleton=event.moves[choice],uniformDraw=float(rng_before.random()),
                            maxProbabilityDifference=difference,
                            batchCdf=np.cumsum(reference['probabilities']).tolist(),
                            singletonCdf=np.cumsum(probs).tolist(),
                            batchChoice=reference['choice'],singletonChoice=choice,
                            originalBatchChoiceExactlyReproduced=True))
                    choice=reference['choice']
                if player==side:
                    row=next(rows);assert row['ply']==ply and row['move']==move
                    k=event.moves.index(move)
                    error=max(abs(float(value[0])-row['value']),abs(float(probs[k])-row['probability']) if style else abs(float(lp[k])-row['logprob']))
                    maximum_error=max(maximum_error,error);assert error<=3e-4,(seed,ply,error)
                    counts['candidateDecisions']+=1
            assert event.moves[choice]==move,(seed,ply,'choice mismatch')
            env.step(move)
        assert next(rows,None) is None and env.audit()['fen']==game['fen'] and list(env.terminal)==game['terminal']
        counts['games']+=1

    for spec in plan['evaluation']['neural']:
        points=[];local=Counter()
        for block,offset in enumerate(range(0,len(spec['seeds']),64)):
            path=folder/'evaluation'/(spec['id']+f'-block-{block}')
            allocation=allocate(spec['seeds'][offset:offset+64],len(spec['seeds'][offset:offset+64])//2,['opponent'],np.random.default_rng(spec['allocationSeed']+block))
            request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in allocation];assert read(path/'request.json')==request
            data=read(path/'collection.json');assert read(path/'audit.json')==audit_collection(data,request,identities[spec['candidate']],{'opponent':identities[spec['opponent']]})
            batch_reference=replay_neural_batch(data['games'],models[spec['candidate']],models[spec['opponent']])
            for game in data['games']:
                replay_game(game,models[spec['candidate']],models[spec['opponent']],None,local,batch_reference);points.append(game['learnerPoints'])
        paired=np.array([(points[i]+points[i+1])/2 for i in range(0,len(points),2)])
        summary=read(folder/'evaluation'/(spec['id']+'-summary.json'))
        assert summary['points']==sum(points) and summary['pairedPoints']==paired.tolist() and summary['games']==len(points)
        assert summary==gate['comparisons'][spec['id']] and summary['pointRate']==float(paired.mean())
        rng=np.random.default_rng(spec['bootstrapSeed']);interval=np.quantile(paired[rng.integers(len(paired),size=(10000,len(paired)))].mean(1),[.025,.975]).tolist()
        assert summary['paired95Interval']==interval
        neural[spec['id']]=summary;group_certificates[spec['id']]=local
    for arm in ('control','certified'):
        rules[arm]={}
        for spec in plan['evaluation']['rules']:
            name=arm+'-'+spec['style'];path=folder/'evaluation'/(name+'.json');data=read(path);local=Counter()
            assert [(g['seed'],g['candidateWhite']) for g in data['games']]==[(s,c) for s in spec['seeds'] for c in (True,False)]
            assert data['modelDigest']==identities[arm] and read(folder/'evaluation'/(name+'-audit.json'))==audit_rules(data)
            for game in data['games']:replay_game(game,models[arm],None,spec['style'],local)
            rules[arm][spec['style']]={k:data[k] for k in ('points','gameCount','pairedPoints')}
            assert rules[arm][spec['style']]==gate['rules'][arm][spec['style']]
            group_certificates[name]=local
    delta={s:(rules['certified'][s]['points']-rules['control'][s]['points'])/rules['control'][s]['gameCount'] for s in rules['control']}
    limits=plan['evaluation']['gate'];signal=neural['certified-v-control']['pointRate']>=limits['minHeadToHead'] and neural['certified-v-warm']['pointRate']>=limits['minWarm'] and all(v>=-limits['maxRuleRegression'] for v in delta.values())
    assert gate['diagnosticSignalPassed']==signal and gate['rulePointRateDifference']==delta
    assert counts['games']==gate['evaluationGames']==plan['evaluation']['expectedGames']
    assert identities=={k:state_digest(m) for k,m in models.items()}
    for p,h in plan['hashes'].items():assert sha(ROOT/p)==h,p
    for p in folder.rglob('*'):
        if p.is_file():evidence[str(p.relative_to(ROOT))]=sha(p)
    report=dict(passed=True,diagnosticSignalPassed=signal,checkedAt=datetime.now(timezone.utc).isoformat(),planSha256=sha(a.plan),auditorSha256=sha(__file__),sourcePinsVerified=len(plan['hashes']),neural=neural,rules=rules,rulePointRateDifference=delta,counts=counts,maxPredictionError=maximum_error,certificates=group_certificates,falseCertificates=0,bothPlayerChoicesReplayed=True,modelUpdates=0,newGames=0,clockedStrengthEvidence=False,elapsedSeconds=time.monotonic()-started,evidenceHashes=evidence,limitations='One frozen model; unclocked local games. Independent physical-coordinate private mask and referee attack audit after inference. Does not prove hidden safety or historical/arena strength.')
    report.update(batchAuditorSha256=sha(Path(__file__).with_name('replay_neural_batch.py')),
        everyOriginalBatchChoiceExactlyReproduced=True,
        maxSingletonProbabilityDifference=max_probability_difference,
        singletonNumericalDifferences=singleton_differences,
        earlierAuditFailure='results/selfplay-certified-policy-audit-failure-2026-11-11.log')
    with a.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('evidenceHashes','neural','rules')},indent=2))


if __name__=='__main__':main()
