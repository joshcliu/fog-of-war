"""Generate complete population games and intervene on several moves from the same history."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.plan_returns.terminal_selfplay import audited_scores
from benchmarks.submission_composition.study import read, sha
from research.fitted_private_search import FittedSeat, fork_defender, state_vector
from research.full_menu_player import Player
from research.private_action_returns import Returns
from research.terminal_plan_player import load

PLAN=ROOT/"benchmarks/plans/private-fitted-search-player-2026-11-16-v1.json"


@lru_cache(maxsize=1)
def assets():
    p=read(PLAN)
    return p, Player(ROOT/p["encoder"]), Returns(ROOT/p["defenderReturns"]), load(ROOT/p["defenderWeights"])


def defender(side, seed, fit, mode, checkpoint):
    p, encoder, returns, weights=assets()
    if mode=="mirror":
        return FittedSeat(side,encoder,seed,fit,p,checkpoint)
    return Seat(side,encoder,np.random.default_rng(seed),"plan" if mode=="reward" else "factored",
                weights=weights,returns=returns)


def points(end, side):
    return .5 if end[0]=="1/2-1/2" else float((end[0]=="1-0")==side)


def branch(board, repetitions, actor, opponent, move):
    side=board.turn
    b=board.copy(stack=False)
    reps=repetitions.copy()
    own=deepcopy(actor.history)
    other=fork_defender(opponent)
    actions=[]
    views=[]
    for current in (own,other.history):
        if b.turn!=side:
            move,legal=other.choose()
            assert set(legal)==set(fow_moves(b))
        assert move in fow_moves(b)
        current.tracker.record_move(move)
        b.push(move)
        actions.append(move.uci())
        reps[position_key(b)]+=1
        end=outcome(b,reps)
        if end is not None:
            return None,points(end,side),actions,views
        for h in (own,other.history):
            h.observe(observation(b,h.white))
        views.append(own.tracker.current)
    return state_vector(own,actor.encoder),None,actions,views


def play(fit, actor_seed, rival_seed, mode, white, checkpoint, mirror_checkpoint, sample_rng=None, phase=0):
    p,encoder,_,_=assets()
    actor=FittedSeat(white,encoder,actor_seed,fit,p,checkpoint)
    other=defender(not white,rival_seed,fit,mode,mirror_checkpoint)
    seats={white:actor,not white:other}
    board=FowBoard()
    reps=Counter({position_key(board):1})
    clocks=[180.,180.]
    pending=[0.,0.]
    moves=[];charges=[]; views=[]; rows=[];states=[]
    own_turn=0
    while True:
        end=outcome(board,reps)
        if end is not None:
            break
        assert len(moves)<800
        for color,seat in seats.items():
            tic=time.monotonic()
            seat.history.observe(observation(board,color))
            pending[int(not color)]+=time.monotonic()-tic
        views.append(actor.history.tracker.current)
        current=seats[board.turn]
        tic=time.monotonic()
        if current is actor:
            menu,state,x,prior,allowed=actor.menu()
            index=actor.select(x,prior,allowed)
            move=menu[index]
            states.append(state)
        else:
            move,menu=other.choose()
        seat=int(not board.turn)
        charge=pending[seat]+time.monotonic()-tic
        assert 0<=charge<clocks[seat] and set(menu)==set(fow_moves(board)) and move in menu
        if current is actor:
            if sample_rng is not None and own_turn%4==phase:
                top=allowed[np.argsort(-prior[allowed],kind="stable")[:3]]
                remaining=np.setdiff1d(allowed,top)
                uniform=sample_rng.choice(remaining,size=min(2,len(remaining)),replace=False)
                proposed=sorted({index,*map(int,top),*map(int,uniform)})
                next_states=[]; endpoints=[]; exposure=[]
                witness=None
                for j in proposed:
                    successor,terminal,actions,sights=branch(board,reps,actor,other,menu[j])
                    next_states.append(np.zeros_like(state) if successor is None else successor)
                    endpoints.append(np.nan if terminal is None else terminal)
                    exposure.append(len(actions)==1 and terminal==0.)
                    if j==index:
                        witness=(len(moves),actions,sights,terminal)
                assert witness is not None
                rows.append(dict(x=x[proposed], next=np.stack(next_states), endpoints=np.array(endpoints),
                                 lost=np.array(exposure), prior=prior[proposed], selected=proposed.index(index),
                                 state=state, witness=witness))
            own_turn+=1
        pending[seat]=0.
        current.history.tracker.record_move(move)
        moves.append(move.uci())
        charges.append(charge)
        clocks[seat]+=2.-charge
        board.push(move)
        reps[position_key(board)]+=1
    score=points(end,white)
    for r in rows:
        ply,actions,sights,terminal=r.pop("witness")
        assert moves[ply:ply+2]==actions and views[ply+1:ply+1+len(sights)]==sights
        assert (terminal is not None)==(ply+len(actions)==len(moves))
        if terminal is not None:
            assert terminal==score
    opening=hashlib.sha256(" ".join(moves[:8]).encode()).hexdigest()
    record=dict(result=end[0],reason=end[1],points=score,clocks=clocks,moves=moves,charges=charges,
                opening=opening,seeds=[actor_seed,rival_seed],white=white,opponent=mode)
    return record,np.asarray(states),rows


def shard(job):
    fit,generation,offset,checkpoint,folder=job
    p=assets()[0]
    path=folder/f"games-{offset:02d}.jsonl"
    samples=[]
    with path.open("x") as stream:
        for g in range(offset,p["gamesPerRound"],8):
            base=p["trainingSeed"]+100000*p["seeds"].index(fit)+10000*generation+4*g
            mode=("reward","factored","mirror")[(g//2)%3]
            white=bool(g%2)
            record,states,rows=play(fit,base,base+1,mode,white,checkpoint,checkpoint,
                                    np.random.default_rng(base+2),(g//6)%4)
            stream.write(json.dumps(dict(**record,pair=g//2,index=g,interventions=len(rows)))+"\n")
            samples.append((g,record["opening"],record["points"],states,rows))
    audit,_=audited_scores(path)
    assert len(audit)==len(samples)
    return samples,sha(path)


def collect(fit,generation,checkpoint,out):
    folder=out/f"{fit}-generation-{generation}"
    folder.mkdir()
    jobs=[(fit,generation,i,checkpoint,folder) for i in range(8)]
    games=[];pins={}
    with ProcessPoolExecutor(4) as pool:
        for i,(data,digest) in enumerate(pool.map(shard,jobs)):
            games.extend(data)
            pins[f"games-{i:02d}.jsonl"]=digest
    assert sorted(v[0] for v in games)==list(range(assets()[0]["gamesPerRound"]))
    return games,pins
