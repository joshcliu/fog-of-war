"""Counterfactual policy improvement. Full states live in the training simulator only."""
import copy
from dataclasses import dataclass

import numpy as np
import torch

from research.selfplay.environment import Environment
from research.selfplay.private import PrivateStream, pad_actions


@dataclass
class Memory:
    hidden: torch.Tensor
    spatial: torch.Tensor


def observe(model, events, hidden):
    features=torch.from_numpy(np.stack([e.features for e in events]))
    h,z=model.observe(features,hidden)
    return Memory(h,z)


def policy(model, events, mem):
    actions,mask=pad_actions(events)
    return model.decision(mem.hidden,mem.spatial,torch.from_numpy(actions),torch.from_numpy(mask))[0]


def sample(moves, probabilities, point):
    cdf=np.cumsum(probabilities[:len(moves)],dtype=np.float64)
    return moves[min(len(moves)-1,int(np.searchsorted(cdf,cdf[-1]*point,side="right")))]


def private_logits(model, requests, side, events):
    """Rebuild memory from the actor's own transcript; usable during fitting or deployment."""
    history=PrivateStream(side)
    memory=model.initial_state(1)
    for ply,view in enumerate(requests):
        event=history.observe(view)
        state=observe(model,[event],memory);memory=state.hidden
        if ply in events:history.record_move(events[ply])
    if not event.own_turn:raise ValueError("Expected a private decision endpoint")
    return event.moves,policy(model,[event],state)[0]


@torch.inference_mode()
def play_to(models,seed,stop_ply,max_plies):
    env=Environment()
    state={s:observe(model,[env.events[s]],model.initial_state(1)) for s,model in models.items()}
    rng=np.random.default_rng(seed);views={s:[] for s in models};own={s:{} for s in models}
    # Store only data accessible to the respective player.
    while env.terminal is None:
        ply=len(env.moves);side=env.side_to_move
        for s in models:views[s].append(env._streams[s].tracker.current)
        if ply==stop_ply:return env,state,views,own
        if ply==max_plies:raise TimeoutError("Unfinished game at the registered ply limit")
        event=env.events[side]
        probs=policy(models[side],[event],state[side]).softmax(-1)[0].numpy()
        move=sample(event.moves,probs,rng.random())
        own[side][ply]=move
        env.step(move)
        if env.terminal is None:
            state={s:observe(model,[env.events[s]],state[s].hidden) for s,model in models.items()}
    return env,state,views,own


@torch.inference_mode()
def fork_returns(models,env,state,repeat_seed,max_plies):
    """Force every legal action in training. Afterward both seats act on private inputs."""
    root_side=env.side_to_move;actions=env.events[root_side].moves
    games=[copy.deepcopy(env) for _ in actions]
    for game,action in zip(games,actions):game.step(action)
    active=[i for i,g in enumerate(games) if g.terminal is None]
    hidden={s:x.hidden.expand(len(active),-1).contiguous() for s,x in state.items()}
    rng=np.random.default_rng(repeat_seed)
    while active:
        seat=games[active[0]].side_to_move
        if len(games[active[0]].moves)>=max_plies:raise TimeoutError("Unfinished branch at registered ply limit")
        events={s:[games[i].events[s] for i in active] for s in models}
        mem={s:observe(model,events[s],hidden[s]) for s,model in models.items()}
        probs=policy(models[seat],events[seat],mem[seat]).softmax(-1).numpy()
        point=rng.random()  # Matched random quantile for every sibling at this ply.
        keep=[]
        for j,i in enumerate(active):
            game=games[i]
            assert game.side_to_move==seat
            game.step(sample(events[seat][j].moves,probs[j],point))
            if game.terminal is None:keep.append(j)
        hidden={s:x.hidden[keep] for s,x in mem.items()}
        active=[active[j] for j in keep]
    base=len(env.moves)
    return [dict(moves=g.moves[base:],result=g.terminal[0],reason=g.terminal[1]) for g in games]


def value(result,white):
    return 0. if result=="1/2-1/2" else (1. if (result=="1-0")==white else -1.)


def target(prior, returns):
    """The private target is affine in each action's terminal value across hidden worlds."""
    prior=np.asarray(prior,dtype=np.float64)
    q=np.asarray(returns,dtype=np.float64).mean(axis=0)
    if q.shape!=prior.shape or not np.isfinite(q).all() or (np.abs(q)>1).any():
        raise ValueError("Expected bounded terminal action returns")
    if (prior<0).any() or not np.isclose(prior.sum(),1.):
        raise ValueError("Expected a probability distribution over the legal menu")
    prior=prior/prior.sum()
    return prior*(1.+.4*(q-np.dot(prior,q)))
