"""Test persistent latent private plans against matched per-move resampling."""
from collections import Counter, defaultdict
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

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
sys.path.append(str(ROOT/"results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/runtime/site-packages"))
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.private_action_returns import History
from research.four_turn_private_policy import FourTurnPolicy, PlanActor, log_probabilities


@dataclass
class Block:
    family: str
    seat: str
    game: str
    start: int
    state: np.ndarray
    decisions: list


def collect(plan, encoder):
    folder=ROOT/plan["corpus"]
    manifest=read(folder/"manifest.json")
    archived=read(ROOT/plan["archive"]/"manifest.json")
    assert archived["bothTop20"] and manifest["sourceManifestSha256"]==sha(ROOT/plan["archive"]/"manifest.json")
    corpus=folder/"private-trajectories.jsonl.gz"
    assert manifest["trajectoriesSha256"]==sha(corpus)
    prefix=read(folder/"private-prefixes.json")
    excluded={c["originSeed"] for c in read(ROOT/plan["excludeOriginPlan"])["cases"].values()}
    data=defaultdict(list)
    with gzip.open(corpus,"rt") as f:
        for line in f:
            row=json.loads(line)
            if row["split"] not in ("train","validation") or row["group"] in excluded:
                continue
            side=row["prefix"]
            history=History(side=="white")
            indices=[i for i,(own,_) in enumerate(row["events"]) if i>=8 and own is not None]
            blocks=[indices[i:i+4] for i in range(0,len(indices),4)]
            rng=random.Random(f"{plan['seed']}/{row['game']}/{side}")
            picked=rng.sample(blocks,min(3,len(blocks)))
            membership={ply:seq[0] for seq in picked for ply in seq}
            active={}
            history.observe(prefix[side]["observations"][0])
            for ply,(action,view) in enumerate(row["events"]):
                if action:
                    move=chess.Move.from_uci(action)
                    if ply in membership:
                        moves=history.tracker.legal_moves()
                        menu=history.menu(moves,encoder)
                        start=membership[ply]
                        if start==ply:
                            state=encoder.states(history.view,history.memory[:64],True,ply)[0]
                            active[start]=Block(row["group"],side,row["game"],ply,state,[])
                        active[start].decisions.append((menu,moves.index(move)))
                    history.tracker.record_move(move)
                history.observe(view)
            assert all(len(active[s[0]].decisions)==len(s) for s in picked)
            data[row["split"]].extend(active.values())
    assert not {b.family for b in data["train"]} & {b.family for b in data["validation"]}
    return data


class Network(nn.Module):
    def __init__(self, first):
        super().__init__()
        self.mix=nn.Linear(first.state.size,8)
        self.hidden=nn.Linear(first.decisions[0][0].features.shape[1],64)
        self.scores=nn.Linear(64,8)

    def probabilities(self, states, features, base, valid):
        mix=self.mix(states).log_softmax(-1)
        raw=self.scores(self.hidden(features).relu())+base[...,None]
        options=raw.masked_fill(~valid[...,None],-1e9).log_softmax(dim=2)
        return mix,options


def batch(rows):
    n=len(rows)
    width=max(len(menu.prior) for b in rows for menu,_ in b.decisions)
    features=np.zeros((n,4,width,rows[0].decisions[0][0].features.shape[1]),dtype=np.float32)
    base=np.zeros((n,4,width),dtype=np.float32)
    valid=np.zeros((n,4,width),dtype=bool)
    valid[:,:,0]=True
    targets=np.zeros((n,4),dtype=np.int64)
    present=np.zeros((n,4),dtype=bool)
    for i,b in enumerate(rows):
        for t,(menu,target) in enumerate(b.decisions):
            k=len(menu.prior)
            features[i,t,:k]=menu.features
            base[i,t,:k]=menu.prior
            valid[i,t,:k]=True
            targets[i,t]=target
            present[i,t]=True
    tensors=[np.stack([b.state for b in rows]),features,base,valid,targets,present]
    return tuple(torch.from_numpy(v) for v in tensors)


def losses(net, packed, persistent):
    states,features,base,valid,chosen,present=packed
    mix,experts=net.probabilities(states,features,base,valid)
    observed=experts.gather(2,chosen[:,:,None,None].expand(-1,-1,1,8)).squeeze(2)
    if persistent:
        likelihood=(mix+(observed*present[:,:,None]).sum(1)).logsumexp(-1)
    else:
        likelihood=((mix[:,None,:]+observed).logsumexp(-1)*present).sum(1)
    return -likelihood/present.sum(1)


def fit(plan, rows, persistent):
    torch.manual_seed(plan["seed"])
    net=Network(rows[0])
    opt=torch.optim.AdamW(net.parameters(),lr=.001)
    groups=defaultdict(list)
    for row in rows:
        groups[row.family].append(row)
    names=sorted(groups)
    rng=random.Random(plan["seed"])
    epoch_scores=[]
    for _ in range(12):
        epoch=[rng.choice(groups[rng.choice(names)]) for _ in rows]
        scores=[]
        for i in range(0,len(epoch),48):
            loss=losses(net,batch(epoch[i:i+48]),persistent).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            scores.append(loss.item())
        epoch_scores.append(float(np.mean(scores)))
    return net.eval(),epoch_scores


def assess(policy, net, blocks):
    by_family=defaultdict(lambda:defaultdict(list))
    forecast=[]
    gen=np.random.default_rng(156023444)
    for block in blocks:
        start=policy.start(block.state)
        posterior=start.copy()
        actor=PlanActor(policy,gen)
        rows=[]
        for t,(menu, actual) in enumerate(block.decisions):
            options=policy.experts(menu)
            # Prefix contains only this player's past actions and private observations.
            mixture=posterior if policy.persistent else start
            logp=np.logaddexp.reduce(options+mixture,axis=1)
            assert abs(np.exp(logp).sum()-1)<1e-6
            idx=actor.choose(block.state,menu)
            assert 0<=idx<len(logp)
            nll=-float(logp[actual])
            top=float(actual in np.argsort(-logp,kind="stable")[:3])
            private_step=dict(chosen=actual,logp=logp.round(6).tolist(),sampled=idx,option=int(actor.option))
            rows.append(private_step)
            for phase in ("all","first" if t==0 else "next"):
                by_family[block.family][phase].append([nll,top,-float(menu.prior[actual])])
            posterior=log_probabilities(mixture+options[actual])
        if policy.persistent:
            assert len({r["option"] for r in rows})==1
        forecast.append(dict(game=block.game,seat=block.seat,start=block.start,steps=rows))
    # Check sequential portable predictions against the direct marginal likelihood.
    fixture=blocks[:48]
    offline=losses(net,batch(fixture),policy.persistent).detach().numpy()
    sequential=[np.mean([-step["logp"][step["chosen"]] for step in r["steps"]]) for r in forecast[:len(fixture)]]
    np.testing.assert_allclose(offline,sequential,atol=3e-5)
    return {g:{k:np.mean(v,axis=0).tolist() for k,v in d.items()} for g,d in by_family.items()},forecast


def main(path):
    plan=read(path)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    corpus=ROOT/plan["corpus"]
    assert sha(ROOT/plan["prior"])==plan["priorSha256"]
    sources=[path,Path(__file__),ROOT/"research/four_turn_private_policy.py",ROOT/"research/private_action_returns.py",
             ROOT/"research/full_menu_player.py",ROOT/"vendor/mit-starter/uniform_random.py",ROOT/plan["prior"],
             ROOT/plan["excludeOriginPlan"],corpus/"manifest.json",corpus/"private-prefixes.json"]
    save(out/"pins.json",{str(p.relative_to(ROOT)):sha(p) for p in sources})
    torch.set_num_threads(4)
    panels=collect(plan,Player(ROOT/plan["prior"]))
    counts={s:dict(blocks=len(rows),games=len({r.game for r in rows}),families=len({r.family for r in rows}),
                   lengths=dict(Counter(len(r.decisions) for r in rows)),
                   decisions=sum(len(r.decisions) for r in rows)) for s,rows in panels.items()}
    save(out/"dataset.json",counts)
    print(counts,flush=True)
    results={}
    groups={}
    for mode in ("redraw","persistent"):
        persistent=mode=="persistent"
        net,loss=fit(plan,panels["train"],persistent)
        weights=out/(mode+".json")
        save(weights,dict(persistent=persistent,weights={k:v.detach().numpy().tolist() for k,v in net.named_parameters()}))
        groups[mode],forecast=assess(FourTurnPolicy(weights),net,panels["validation"])
        with gzip.open(out/(mode+"-private-predictions.jsonl.gz"),"wt") as f:
            for record in forecast:
                f.write(json.dumps(record,separators=(",",":"))+"\n")
        results[mode]={phase:np.mean([d[phase] for d in groups[mode].values() if phase in d],axis=0).tolist()
                       for phase in ("all","first","next")}
        results[mode].update(sha256=sha(weights),epochLoss=loss)
        print(mode,results[mode]["next"],flush=True)
    keys=sorted(g for g in groups["redraw"] if "next" in groups["redraw"][g])
    delta=np.array([groups["redraw"][g]["next"][0]-groups["persistent"][g]["next"][0] for g in keys])
    rng=np.random.default_rng(plan['seed'])
    ci=np.quantile(rng.choice(delta,(8000,len(keys)),replace=True).mean(1),[.025,.975]).tolist()
    p=results["persistent"]
    checks=dict(families=len(keys)>=100,followupLogLoss=bool(delta.mean()>=.02 and ci[0]>0),
                beatsPrior=bool(p["all"][0]<p["all"][2]),followupTop3=bool(p["next"][1]>=results["redraw"]["next"][1]-.02))
    save(out/"family-scores.json",groups)
    report=dict(results=results,metricOrder=["meanMoveNLL","top3","frozenPriorNLL"],checks=checks,passed=all(checks.values()),
                pairedFollowupImprovement95=ci,followupFamilies=len(keys),strengthMeasured=False)
    save(out/"review.json",report)
    print(checks,ci,flush=True)


if __name__=="__main__":
    with compute_slot("fit and verify causal four-turn latent private strategies"):
        main(Path(sys.argv[1]).resolve())
