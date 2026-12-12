"""Terminal fixed-model replay and complete-ledger review of the sighting pilot."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    import numpy as np
    import torch
    from benchmarks.selfplay_foundation.monitor_sighting_policy import audit, read, sha
    from benchmarks.selfplay_foundation.audit_league import audit_collection, audit_rules
    from research.selfplay.bot import load
    from research.selfplay.sighting_policy import load_sighting, SightingPolicy
    from research.selfplay.environment import Environment
    from research.selfplay.private import pad_actions
    from research.selfplay.league import allocate
    from research.selfplay.evaluation import rule_choice
    from research.selfplay.episodes import state_digest
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    torch.set_num_threads(1);started=time.monotonic();plan=read(args.plan);folder=ROOT/plan['output']
    job=read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert job['status']=='completed' and job['returncode']==0
    gate=read(folder/'gate.json');assert gate['passed'] and gate['executionComplete']
    assert gate['planSha256']==sha(args.plan)
    assert sha(folder/'environment.txt')==plan['runtime']['freezeSha256']
    training=audit(args.plan);assert len(training['runs'])==len(plan['runs'])==2
    models={'parent':load(ROOT/plan['parent']['path'])};assert state_digest(models['parent'])==plan['parent']['stateDigest']
    for spec,row in zip(plan['runs'],training['runs']):
        assert row['id']==spec['id'] and row['targetReached']
        entry=row['final'];assert gate['finalCheckpoints'][spec['id']]==entry
        data=torch.load(ROOT/entry['path'],map_location='cpu',weights_only=True)
        assert data['sourcePlanSha256']==sha(args.plan) and data['warmStartSha256']==plan['parent']['sha256']
        assert data['trainingDecisions']==row['decisions'] and data['trainingUpdates']==row['updates']
        assert data['runId']==spec['id'] and data['useSightings']==spec['useSightings']
        models[spec['id']]=load_sighting(ROOT/entry['path'])
        assert state_digest(models[spec['id']])==entry['stateDigest']
        initial=SightingPolicy.from_policy(models['parent'],use_sightings=spec['useSightings'])
        assert state_digest(initial)==read(folder/spec['id']/'summary.json')['initialStateDigest']
    before={k:state_digest(m) for k,m in models.items()}
    maximum_error=0.;decisions=0;all_games=0;neural={};rules={};evidence=dict(training['evidenceHashes'])

    @torch.no_grad()
    def replay_game(game,candidate,opponent=None,style=None):
        """Replay both players' private views and their registered action RNGs."""
        nonlocal maximum_error,decisions
        side=game['candidateWhite'] if style else game['learnerWhite'];seed=game['seed']
        env=Environment();states={side:candidate.initial_state(1)}
        if opponent is not None:states[not side]=opponent.initial_state(1)
        rngs={side:np.random.default_rng(np.random.SeedSequence([seed,int(side),0])),
              not side:np.random.default_rng(np.random.SeedSequence([seed,int(side),1]))}
        rows=iter(game['candidateDecisions'] if style else game['learnerDecisions'])
        for ply,move in enumerate(game['moves']):
            enc={}
            for player,model in [(side,candidate)]+([] if opponent is None else [(not side,opponent)]):
                states[player],enc[player]=model.observe(torch.tensor(env.events[player].features[None]),states[player])
            player=env.side_to_move;event=env.events[player]
            if style and player!=side:
                choice=rule_choice(event,rngs[player],style)
            else:
                model=candidate if player==side else opponent
                actions,mask=pad_actions([event]);logits,value=model.decision(states[player],enc[player],torch.tensor(actions),torch.tensor(mask))
                lp=logits.log_softmax(-1)[0].numpy()
                probs=(logits.softmax(-1)[0].numpy() if style else np.exp(lp)).astype(np.float64)
                probs/=probs.sum();choice=int(rngs[player].choice(len(event.moves),p=probs))
                if player==side:
                    record=next(rows);assert record['ply']==ply and record['move']==move
                    k=event.moves.index(move)
                    error=max(abs(float(value[0])-record['value']),
                        abs(float(probs[k])-record['probability']) if style else abs(float(lp[k])-record['logprob']))
                    maximum_error=max(maximum_error,error);assert error<=3e-4,(seed,ply,error)
                    decisions+=1
            assert event.moves[choice]==move,('Replayed choice mismatch',seed,ply,event.moves[choice],move)
            env.step(move)
        assert next(rows,None) is None and env.audit()['fen']==game['fen']

    for spec in plan['evaluation']['neural']:
        points=[];model=models[spec['candidate']];opponent=models[spec['opponent']]
        for block,offset in enumerate(range(0,len(spec['seeds']),64)):
            batch=folder/'evaluation'/(spec['id']+f'-block-{block}')
            seeds=spec['seeds'][offset:offset+64]
            allocation=allocate(seeds,len(seeds)//2,['opponent'],np.random.default_rng(spec['allocationSeed']+block))
            request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in allocation]
            assert read(batch/'request.json')==request;report=read(batch/'collection.json')
            assert read(batch/'audit.json')==audit_collection(report,request,before[spec['candidate']],{'opponent':before[spec['opponent']]})
            for game in report['games']:replay_game(game,model,opponent=opponent);points.append(game['learnerPoints'])
            for path in batch.iterdir():
                if path.is_file():evidence[str(path.relative_to(ROOT))]=sha(path)
        paired=np.array([(points[i]+points[i+1])/2 for i in range(0,len(points),2)])
        summary=read(folder/'evaluation'/(spec['id']+'-summary.json'))
        assert summary['pairedPoints']==paired.tolist() and summary['games']==len(points) and summary['points']==sum(points)
        assert summary['pointRate']==float(paired.mean()) and gate['comparisons'][spec['id']]==summary
        rng=np.random.default_rng(spec['bootstrapSeed']);bootstrap=paired[rng.integers(len(paired),size=(10000,len(paired)))].mean(1)
        np.testing.assert_array_equal(np.quantile(bootstrap,[.025,.975]),summary['paired95Interval'])
        neural[spec['id']]=summary;all_games+=len(points)
    for arm in ('control','sighting'):
        rules[arm]={}
        for spec in plan['evaluation']['rules']:
            name=arm+'-'+spec['style'];path=folder/'evaluation'/(name+'.json');report=read(path)
            assert [(g['seed'],g['candidateWhite']) for g in report['games']]==[(s,c) for s in spec['seeds'] for c in (True,False)]
            assert report['modelDigest']==before[arm] and read(folder/'evaluation'/(name+'-audit.json'))==audit_rules(report)
            for game in report['games']:replay_game(game,models[arm],style=spec['style'])
            rules[arm][spec['style']]={k:report[k] for k in ('points','gameCount','pairedPoints')}
            all_games+=report['gameCount'];evidence[str(path.relative_to(ROOT))]=sha(path)
    delta={s:(rules['sighting'][s]['points']-rules['control'][s]['points'])/rules['control'][s]['gameCount'] for s in rules['control']}
    limits=plan['evaluation']['diagnosticGate']
    signal=(neural['sighting-v-control']['pointRate']>=limits['minHeadToHead']
            and neural['sighting-v-parent']['pointRate']>=limits['minParent']
            and all(v>=-limits['maxRuleRegression'] for v in delta.values()))
    assert gate['diagnosticSignalPassed']==signal and gate['rulePointRateDifference']==delta
    assert all_games==gate['evaluationGames']==plan['evaluation']['expectedGames']
    assert before=={k:state_digest(m) for k,m in models.items()}
    for path,value in plan['hashes'].items():assert sha(ROOT/path)==value
    for path in folder.rglob('*'):
        if path.is_file() and '/batch-' not in str(path):evidence[str(path.relative_to(ROOT))]=sha(path)
    result=dict(passed=True,diagnosticSignalPassed=signal,checkedAt=datetime.now(timezone.utc).isoformat(),
        planSha256=sha(args.plan),auditorSha256=sha(__file__),sourcePinsVerified=len(plan['hashes']),
        trainingRuns=training['runs'],neural=neural,rules=rules,rulePointRateDifference=delta,
        evaluationGames=all_games,replayedCandidateDecisions=decisions,maxPredictionError=maximum_error,
        replayedBothPlayerChoices=True,evidenceHashes=evidence,newGames=0,newUpdates=0,clockedStrengthEvidence=False,
        elapsedSeconds=time.monotonic()-started,
        limitations='Replays all fixed-model evaluation choices from private observations and registered RNGs. Audits training digests and records without retraining optimizer trajectories. One family, unclocked local diagnostics; no default promotion.')
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='evidenceHashes'},indent=2))


if __name__=='__main__':main()
