"""Compare two moves on the same hypothesis, committing only complete paired rollouts."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import copy
import json
import os
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from research.full_menu_player import Player, move_features, private_view
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


class Seat:
    def __init__(self, side, rights=None):
        self.side=side
        self.tracker=ObservationTracker(side,rights)
        self.memory=np.zeros(64,dtype=np.uint8)
        self.view=None

    def see(self, chars):
        self.tracker.observe(chars)
        self.view=private_view(chars,self.side)
        self.memory=np.where(self.view,self.view,self.memory)

    def clone(self):
        seat=copy(self)
        seat.tracker=copy(self.tracker)
        return seat

    def pick(self,model,ply,quantile):
        menu=sorted(self.tracker.legal_moves(),key=chess.Move.uci)
        assert menu
        flip=0 if self.side else 56
        fr=np.array([m.from_square^flip for m in menu])
        to=np.array([m.to_square^flip for m in menu])
        pm=np.array([(m.promotion or 1)-1 for m in menu])
        state=model.states(self.view,self.memory,True,ply)[0]
        logits=model.policy(state,move_features(self.view,fr,to,pm)).astype(float)
        weights=np.exp(logits-logits.max()).cumsum()
        return menu[min(len(menu)-1,int(np.searchsorted(weights,quantile*weights[-1],side="right")))],menu


def line(model,root,initial,action,ply,horizon,seed,deadline):
    board=root.copy(stack=False)
    focal=board.turn
    rng=random.Random(seed)
    seats={s:seat.clone() for s,seat in initial.items()}
    positions=Counter([position_key(board)])
    steps=0
    while time.perf_counter()<deadline:
        end=outcome(board,positions)
        if end is not None:
            points={"1-0":float(focal),"0-1":float(not focal),"1/2-1/2":.5}[end[0]]
            return points,steps,True
        if steps==horizon:
            signed=[]
            for side in (focal,not focal):
                seat=seats[side]
                state=model.states(seat.view,seat.memory,board.turn==side,ply+steps)[0]
                signed.append(float(model.values(state)))
            return (2+signed[0]-signed[1])/4,steps,False
        mover=seats[board.turn]
        if steps==0:
            move=action
        else:
            move,menu=mover.pick(model,ply+steps,rng.random())
            assert set(menu)==set(fow_moves(board)),(steps,board.fen(),mover.tracker.current)
        assert move in fow_moves(board)
        mover.tracker.record_move(move)
        board.push(move)
        positions[position_key(board)]+=1
        for side in seats:
            seats[side].see(observation(board,side))
        steps+=1
    return None,steps,False


def evaluate(model,case,horizon,seed,seconds):
    start=time.perf_counter()
    stop=start+seconds-.005
    focal=case["side"]=="white"
    memory=Seat(focal)
    for view in case["views"]:
        memory.see(view)
    actions=list(map(chess.Move.from_uci,case["actions"]))
    assert set(actions)<=set(memory.tracker.legal_moves())
    catalog={}
    order=[]
    rng=random.Random(seed)
    roots=case["roots"]
    sums=np.zeros(2)
    first=0
    pairs=0
    plies=0
    partial_steps=0
    leaf_counts=Counter()
    root_indices=set()
    while roots and time.perf_counter()<stop:
        if not order:
            order=list(range(len(roots)))
            rng.shuffle(order)
        index=order.pop()
        fen=roots[index]
        if fen not in catalog:
            board=FowBoard(fen)
            assert board.turn==focal and observation(board,focal)==case["views"][-1]
            other=Seat(not focal,board.castling_rights&board.occupied_co[not focal])
            other.see(observation(board,not focal))
            catalog[fen]=board,{focal:memory,not focal:other}
        board,seats=catalog[fen]
        pair_seed=rng.getrandbits(64)
        order_of_actions=(0,1) if pairs%2==0 else (1,0)
        estimates=[None,None]
        costs=0
        ends=[]
        for ai in order_of_actions:
            val,steps,terminal=line(model,board,seats,actions[ai],case["ply"],horizon,pair_seed,stop)
            costs+=steps
            if val is None:
                break
            estimates[ai]=val
            ends.append(terminal)
        if None in estimates or time.perf_counter()>start+seconds:
            partial_steps=costs
            break
        sums+=estimates
        pairs+=1
        plies+=costs
        root_indices.add(index)
        leaf_counts.update("terminal" if flag else "value" for flag in ends)
        if pairs==1:
            first=int(estimates[1]-estimates[0]>.03)
    gain=float((sums[1]-sums[0])/pairs) if pairs else None
    return dict(move=int(gain is not None and gain>.03),first=first,gain=gain,pairs=pairs,
                elapsed=time.perf_counter()-start,plies=plies,partialPlies=partial_steps,
                distinctRootSlots=len(root_indices),leaves=dict(leaf_counts))


def init(model):
    global PLAYER
    PLAYER=Player(model)


def one(task):
    case,repeat,method=task
    seed=method["seed"]+case["originSeed"]*17+repeat
    modes=[("short",method["horizon"]),("terminal",None)]
    if seed%2:modes.reverse()
    trials={k:evaluate(PLAYER,case,h,seed,method["milliseconds"]/1000) for k,h in modes}
    return dict(panel=case["panel"],idx=case["index"],seed=case["originSeed"],repeat=repeat,
                actions=case["actions"],order=[k for k,_ in modes],trials=trials)


def run(path):
    plan=read(path)
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        assert all(sha(ROOT/k)==v for k,v in plan["hashes"].items())
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        try:
            method=plan["method"]
            cases=read(ROOT/plan["origins"])
            affinity=sorted(os.sched_getaffinity(0))
            workers=min(len(affinity),method["workers"])
            save(out/"hardware.json",dict(affinity=affinity,workers=workers,load=os.getloadavg(),
                                          gpus=0,blasThreads=os.environ["OPENBLAS_NUM_THREADS"]))
            tasks=[(case,r,method) for case in cases for r in range(method["forecastRepeats"])]
            random.Random(method["seed"]).shuffle(tasks)
            with ProcessPoolExecutor(workers,initializer=init,initargs=(ROOT/method["model"],)) as pool:
                rows=list(pool.map(one,tasks))
            save(out/"choices.json",rows)
            save(out/"seal.json",dict(choices=sha(out/"choices.json"),model=sha(ROOT/method["model"]),
                                      rows=len(rows),origins=len(cases),plan=sha(path)))
            print("sealed",len(rows),"timed comparisons",flush=True)
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)));raise

if __name__=="__main__":run(Path(sys.argv[1]))
