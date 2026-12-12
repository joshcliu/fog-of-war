"""Independent closed-result review. Run after fetching the full Sketch5 study."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from referee import FowBoard, outcome, position_key, observation
from research.selfplay.bot import load
from research.selfplay.private import PrivateStream,pad_actions
from benchmarks.private_teacher.shadow_actions import exposed
from benchmarks.belief_value.data import sha, save
from benchmarks.compute_slot import compute_slot


def read(path):
    return json.loads(path.read_text())


@torch.no_grad()
def shadow(models, game, counts):
    side=game['spec']['studentWhite']
    stream=PrivateStream(side)
    hidden={key:model.initial_state(1) for key,model in models.items()}
    board=FowBoard()
    for ply, move in enumerate(game['moves']):
        view=game['observations'][ply]
        event=stream.observe(view)
        features=torch.from_numpy(event.features.copy())[None]
        probs={}
        for key,model in models.items():
            hidden[key],z=model.observe(features,hidden[key])
            if event.own_turn:
                actions,mask=pad_actions([event])
                logits,_=model.decision(hidden[key],z,torch.from_numpy(actions),torch.from_numpy(mask))
                probs[key]=logits.softmax(-1)[0].double().numpy()
        if event.own_turn:
            stream.record_move(move)
            risks=np.array([exposed(board,m) for m in event.moves])
            bucket=counts['late' if ply>=40 else 'early']
            bucket['decisions']+=1
            for key,p in probs.items():bucket[key]+=float(p[risks].sum())
        board.push_uci(move)


def review(root):
    plan=read(root/'protocol.json')
    assert plan==read(ROOT/'benchmarks/plans'/(plan['id']+'.json'))
    for name,digest in plan['hashes'].items():
        assert sha(ROOT/name)==digest,name
    assert not read(root/'terminal.json')['failed'] and not (root/'failure.json').exists()
    validation={}
    played=defaultdict(Counter)
    series=defaultdict(set)
    tails=[]
    collection=read(root/'collection.json')
    assert len(collection['summaries'])==256 and collection['failures']==0
    summaries={s['spec']['index']:s for s in collection['summaries']}
    for spec in plan['games']:
        i=spec['index']
        path=root/f'game-{i:04d}'/'game.json'
        game=read(path)
        assert sha(path)==summaries[i]['sha256'] and game['spec']==spec
        board=FowBoard()
        reps=Counter({position_key(board):1})
        side=spec['studentWhite']
        for ply,move in enumerate(game['moves']):
            assert outcome(board,reps) is None and game['observations'][ply]==observation(board,side)
            board.push(board.parse_uci(move))
            reps[position_key(board)]+=1
        assert outcome(board,reps)==(game['result'],game['reason'])
        score=.5 if game['result']=='1/2-1/2' else float((game['result']=='1-0')==side)
        played[spec['opponent']][{0.:'losses',.5:'draws',1.:'wins'}[score]]+=1
        if spec['split']=='validation':validation[i]=score
        series[tuple(game['moves'])].add(spec['split'])
        if score==0 and game['reason']=='King capturable':
            tails.append((len(game['moves']),i,spec,game))
    assert collection['validForComparison']
    result=read(root/'comparison.json')
    assert len(result['validation'])==len(validation)==64
    assert [r['index'] for r in result['validation']]==sorted(validation)
    per=defaultdict(list)
    for r in result['validation']:
        assert validation[r['index']]==r['points']
        per[r['opponent']].append(r)
    errors={k:float(np.mean([r[k+'MSE'] for r in result['validation']])) for k in ('private','full')}
    assert all(abs(errors[k]-result['meanMSE'][k])<1e-10 for k in errors)
    actor=load(ROOT/plan['model'])
    changes={}
    for k,a in result['arms'].items():
        path=root/a['checkpoint']
        assert sha(path)==a['sha256'] and sha(ROOT/plan['model'])==plan['remoteHashes'][plan['model']]
        net=load(path)
        changed=[name for name,t in net.state_dict().items() if not torch.equal(t,actor.state_dict()[name])]
        assert changed and all(name.startswith('actor.') for name in changed)
        changes[k]=changed
    same_arms=all(torch.equal(x,y) for x,y in zip(load(root/'private-actor.pt').parameters(),load(root/'full-actor.pt').parameters()))
    assert not same_arms
    seed=np.random.default_rng(plan['bootstrapSeed'])
    totals=np.zeros(10000)
    for group in per.values():
        deltas=np.array([r['fullMSE']-r['privateMSE'] for r in group]).reshape(-1,2).mean(axis=1)
        totals+=seed.choice(deltas,(10000,len(deltas)),replace=True).sum(axis=1)
    ci=np.quantile(totals/32,[.025,.975])
    assert np.allclose(ci,result['pairedDelta95']) and bool(ci[1]<0)==result['privilegedBaselineGate']
    positions=defaultdict(Counter)
    models={'start':actor,'private':load(root/'private-actor.pt'),'full':load(root/'full-actor.pt')}
    for i in validation:
        shadow(models,read(root/f'game-{i:04d}'/'game.json'),positions)
    # Median-length king loss per opponent, with stable-index tie break. Examples describe
    # reached positions and private visibility before the last student decision.
    examples=[]
    for style in sorted(per):
        rows=sorted((r for r in tails if r[2]['opponent']==style),key=lambda row:(row[0],row[1]))
        if not rows:continue
        n,i,spec,g=rows[len(rows)//2]
        ply=n-1
        side=spec['studentWhite']
        assert side==(ply%2==0)
        board=FowBoard()
        for m in g['moves'][:-1]:board.push_uci(m)
        view=observation(board,side)
        move=g['moves'][-1];board.push_uci(move)
        king=board.king(side)
        import chess
        attackers=[dict(square=chess.square_name(s),piece=board.piece_at(s).symbol(),
                        visibleBefore=view[s]!='?') for s in board.attackers(not side,king)]
        examples.append(dict(game=i,opponent=style,side='White' if side else 'Black',ply=ply,move=move,
                             sampledProbability=float(np.exp(g['studentChoices'][-1]['logp'])),king=chess.square_name(king),attackers=attackers))
    return dict(passed=True,games=len(summaries),strengthGames=0,byOpponent=played,
                sharedFullTrajectoriesAcrossSplits=sum(len(v)>1 for v in series.values()),changes=changes,
                shadowExpectedKingExposures=positions,meanMSE=errors,byOpponentMSE={s:{k:np.mean([r[k+'MSE'] for r in rs]) for k in errors} for s,rs in per.items()},
                pairedDelta95=result['pairedDelta95'],privilegedBaselineGate=result['privilegedBaselineGate'],
                selectedLossExamples=examples)


if __name__=='__main__':
    with compute_slot('closed student outcomes review'):
        torch.set_num_threads(1)
        result=review(ROOT/'results/sketch5-student-outcomes-2026-11-14-v1')
        out=ROOT/'results/local-student-outcomes-review-2026-11-14-v1'
        out.mkdir(exist_ok=False)
        save(out/'review.json',result)
        print(json.dumps(result,indent=2))
