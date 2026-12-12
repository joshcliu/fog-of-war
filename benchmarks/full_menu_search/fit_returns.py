"""Train survival-conditioned action returns. Referee data creates labels only."""
from collections import defaultdict
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
import random
import sys

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
sys.path.append(str(ROOT/'results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/runtime/site-packages'))
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.branch_iteration.public_dynamics_corpus import opening
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.private_action_returns import ActionMenu, History, Returns


@dataclass
class Example:
    menu: ActionMenu
    target: np.ndarray
    played: int
    points: float
    game: str
    ply: int


def collect(p,prior):
    folder=ROOT/p['corpus']
    manifest=read(folder/'manifest.json')
    archive=read(ROOT/p['archive']/'manifest.json')
    assert archive['bothTop20'] and archive['activeVersionsOnly']
    assert manifest['sourceManifestSha256']==sha(ROOT/p['archive']/'manifest.json')
    corpus=folder/'private-trajectories.jsonl.gz'
    assert sha(corpus)==manifest['trajectoriesSha256']
    ids={}
    with gzip.open(corpus,'rt') as f:
        for line in f:
            r=json.loads(line)
            if r['split'] in ('train','validation'):
                info=(r['split'],r['group'])
                assert ids.setdefault(r['game'],info)==info
    panels={s:defaultdict(list) for s in ('train','validation')}
    for meta in archive['games']:
        game=meta['id']
        if game not in ids:
            continue
        path=ROOT/meta['path']
        assert sha(path)==meta['sha256']
        g=read(path)
        split,family=ids[game]
        frames=g['frames']
        assert opening([f['move'] for f in frames[1:9]])==family
        possible=list(range(8,len(frames)-1))
        picks=set(random.Random(f"{p['seed']}/{game}").sample(possible,min(16,len(possible))))
        b=FowBoard()
        actors={s:History(s=='white') for s in ('white','black')}
        for i,frame in enumerate(frames[:-1]):
            for side,actor in actors.items():
                actor.observe(frame[side])
            side='white' if b.turn else 'black'
            actor=actors[side]
            played=chess.Move.from_uci(frames[i+1]['move'])
            if i in picks:
                assert observation(b,b.turn)==frame[side]
                moves=actor.tracker.legal_moves()
                assert set(moves)==set(fow_moves(b))
                menu=actor.menu(moves,prior)
                # All proposed choices share the identical private input. Only
                # this labeler can see the physical attackers on that world.
                target=[]
                for m in moves:
                    b.push(m)
                    target.append(b.is_attacked_by(b.turn,b.king(not b.turn)))
                    b.pop()
                target=np.asarray(target,dtype=bool)
                assert not (menu.certain & ~target).any() and not (~menu.possible & target).any()
                j=moves.index(played)
                pts=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==b.turn)
                if target[j]:
                    assert i+1==len(frames)-1 and pts==0
                panels[split][family].append(Example(menu,target,j,pts,game,i))
            actor.tracker.record_move(played)
            b.push(played)
    assert not (set(panels['train']) & set(panels['validation']))
    return panels


class Network(nn.Module):
    def __init__(self,dim):
        super().__init__()
        self.shared=nn.Linear(dim,64)
        self.out=nn.Linear(64,3)

    def forward(self,features):
        return self.out(self.shared(features).relu())


def train(net,groups,p):
    rng=random.Random(p['seed'])
    groups=list(groups.values())
    opt=torch.optim.AdamW(net.parameters(),lr=.001)
    for _ in range(1000):
        rows=[rng.choice(rng.choice(groups)) for _ in range(80)]
        inds=[[r.played]+rng.choices(range(len(r.target)),k=6) for r in rows]
        xx=np.stack([r.menu.features[js] for r,js in zip(rows,inds)])
        yy=np.stack([r.target[js] for r,js in zip(rows,inds)])
        uncertain=np.stack([(r.menu.possible & ~r.menu.certain)[js] for r,js in zip(rows,inds)])
        logits=net(torch.from_numpy(xx))
        points=torch.tensor([r.points for r in rows],dtype=torch.float32)
        uncertain=torch.from_numpy(uncertain[:,1:])
        survived=torch.from_numpy(~yy[:,0])
        labels=torch.from_numpy(yy.astype(np.float32))
        loss=F.binary_cross_entropy_with_logits(logits[:,0,2],points)
        if survived.any():
            loss=loss+F.binary_cross_entropy_with_logits(logits[survived,0,1],points[survived])
        if uncertain.any():
            loss=loss+F.binary_cross_entropy_with_logits(logits[:,1:,0][uncertain],labels[:,1:][uncertain])
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),5,error_if_nonfinite=True)
        opt.step()


def assess(groups,model,priors,p):
    by_family={}
    evidence=[]
    for family,rows in groups.items():
        totals=defaultdict(list)
        for r in rows:
            risk,factored,direct=model.predictions(r.menu)
            assert np.isfinite(np.concatenate((risk,factored,direct,r.menu.prior))).all()
            choices=model.choices(r.menu)
            for name,k in choices.items():
                totals[name+'ImmediateLoss'].append(float(r.target[k]))
            totals['hazardBrier'].append(np.mean((risk-r.target)**2))
            totals['visibleBrier'].append(np.mean((r.menu.certain.astype(float)-r.target)**2))
            totals['constantHazardBrier'].append(np.mean((priors['hazard']-r.target)**2))
            totals['factoredPointsMSE'].append((factored[r.played]-r.points)**2)
            totals['directPointsMSE'].append((direct[r.played]-r.points)**2)
            totals['constantPointsMSE'].append((priors['points']-r.points)**2)
            evidence.append(dict(family=family,game=r.game,ply=r.ply,legal=len(r.target),played=r.played,
                points=r.points,choices=choices,exposures={m:bool(r.target[j]) for m,j in choices.items()}))
        by_family[family]={k:float(np.mean(v)) for k,v in totals.items()}
    summary={k:float(np.mean([v[k] for v in by_family.values()])) for k in next(iter(by_family.values()))}
    delta=np.asarray([v['directImmediateLoss']-v['factoredImmediateLoss'] for v in by_family.values()])
    rng=np.random.default_rng(p['seed']+1)
    limits=np.quantile(rng.choice(delta,(8000,len(delta)),replace=True).mean(1),[.025,.975])
    checks=dict(legalGeometry=True,improvedOverVisible=summary['hazardBrier']<summary['visibleBrier'],
        improvedOverConstantRisk=summary['hazardBrier']<summary['constantHazardBrier'],
        fewerLossesThanDirect=summary['factoredImmediateLoss']<summary['directImmediateLoss'],
        atMostPriorLosses=summary['factoredImmediateLoss']<=summary['priorImmediateLoss'],
        beatsConstantPoints=summary['factoredPointsMSE']<summary['constantPointsMSE'])
    return dict(scores=summary,criteria=checks,passes=all(checks.values()),families=len(by_family),
        positions=len(evidence),menuLabels=sum(r['legal'] for r in evidence),
        directMinusFactoredExposure95=limits.tolist()),evidence


def run(path):
    p=read(path)
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    save(out/'protocol.json',p)
    assert sha(ROOT/p['base'])==p['baseSha256']
    save(out/'inputs.json',{str(f.relative_to(ROOT)):sha(f) for f in
        [ROOT/p['base'],path,Path(__file__),ROOT/'research/private_action_returns.py',ROOT/'research/full_menu_player.py',
         ROOT/'research/private_attack_map.py',ROOT/p['corpus']/'manifest.json',ROOT/p['archive']/'manifest.json',
         ROOT/'vendor/mit-starter/referee.py',ROOT/'vendor/mit-starter/uniform_random.py']})
    torch.manual_seed(p['seed']);torch.set_num_threads(4)
    panels=collect(p,Player(ROOT/p['base']))
    counts={s:dict(groups=len(g),positions=sum(map(len,g.values())),
                  menuLabels=sum(len(r.target) for rows in g.values() for r in rows)) for s,g in panels.items()}
    print(json.dumps(counts),flush=True);save(out/'dataset.json',counts)
    t=panels['train']
    priors={k:float(np.mean([np.mean([r.points if k=='points' else r.target.mean() for r in rows]) for rows in t.values()]))
            for k in ('points','hazard')}
    fixture=next(iter(t.values()))[0].menu
    net=Network(fixture.features.shape[1])
    train(net,t,p)
    weights=out/'returns.json';save(weights,{k:v.detach().numpy().tolist() for k,v in net.named_parameters()})
    model=Returns(weights)
    with torch.inference_mode():
        risk,cont,direct=net(torch.from_numpy(fixture.features)).sigmoid().numpy().T
        risk=np.where(fixture.certain,1.,np.where(fixture.possible,risk,0.))
        np.testing.assert_allclose(np.array(model.predictions(fixture)),[risk,(1-risk)*cont,direct],atol=2e-6)
    result,rows=assess(panels['validation'],model,priors,p)
    save(out/'validation-decisions.json',rows)
    result.update(modelSha256=sha(weights),priorSha256=p['baseSha256'],trainingMeans=priors,portableParity=True)
    save(out/'qualification.json',result);print(json.dumps(result),flush=True)


if __name__=='__main__':
    with compute_slot('train private action returns and assess public held-out games'):
        run(Path(sys.argv[1]).resolve())
