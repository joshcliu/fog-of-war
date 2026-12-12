"""Separate error due to hypothetical boards from error due to simulated players."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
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
from referee import FowBoard,fow_moves,observation
from uniform_random import candidates
from benchmarks.full_belief.rollout_budget import Seat,line
from research.full_menu_player import Player,move_features
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot

DESIGN=Path(__file__).with_name("survival_actor_design.json")


def certain_loss(private_board,known,move):
    side=private_board.turn
    if private_board.piece_type_at(move.to_square)==chess.KING:
        return False
    private_board.push(move)
    try:
        square=private_board.king(side)
        for attacker in chess.scan_forward(private_board.attackers_mask(not side,square)):
            if not chess.between(attacker,square)&~known:
                return True
        return False
    finally:
        private_board.pop()


class ConservativeSeat(Seat):
    def pick(self,model,ply,quantile):
        tr=self.tracker
        board,legal=candidates(tr.current,self.side,tr.rights,tr.previous)
        menu=sorted(legal,key=chess.Move.uci)
        flip=0 if self.side else 56
        features=move_features(self.view,np.array([m.from_square^flip for m in menu]),
                               np.array([m.to_square^flip for m in menu]),
                               np.array([(m.promotion or 1)-1 for m in menu]))
        state=model.states(self.view,self.memory,True,ply)[0]
        logits=model.policy(state,features).astype(float)
        # The probability remaining inside the sampled bin is uniform conditional
        # on that bin. Reuse it to resample exactly after rejecting an action.
        weights=np.exp(logits-logits.max())
        known=sum(chess.BB_SQUARES[i] for i,c in enumerate(tr.current) if c!="?")
        first=None
        for _ in menu:
            cdf=weights.cumsum()
            target=min(quantile*cdf[-1],np.nextafter(cdf[-1],0.))
            index=int(np.searchsorted(cdf,target,side="right"))
            if first is None:first=index
            if not certain_loss(board,known,menu[index]):
                return menu[index],menu
            lower=cdf[index-1] if index else 0.
            quantile=min(max((target-lower)/weights[index],0.),np.nextafter(1.,0.))
            weights[index]=0.
        return menu[first],menu


def register():
    d=read(DESIGN)
    old=read(ROOT/d["priorOrigins"])
    old_seeds={r["originSeed"] for r in old}
    old_openings={r["opening"] for r in old}
    ordinary=[]
    oracle={}
    skipped=[]
    sources={}
    for c in read(ROOT/d["source"])["cases"]:
        if c["group"]=="forecast":continue
        if c["seed"] in old_seeds or hashlib.sha256(c["opening"].encode()).hexdigest() in old_openings:
            skipped.append(c["id"])
            continue
        log=ROOT/c["trace"]
        replay=log.with_name("replay.json")
        frames=read(replay)["frames"]
        assert " ".join(f["move"] for f in frames[1:9])==c["opening"]
        for path in (log,replay):
            sources[str(path.relative_to(ROOT))]=sha(path)
        row=next(r for r in map(json.loads,log.read_text().splitlines()) if r["ply"]==c["ply"])
        assert row["move"]==c["actions"][0] and len(c["actions"])==2
        b=FowBoard()
        for f in frames[1:c["ply"]+1]:b.push_uci(f["move"])
        side="white" if b.turn else "black"
        views=[f[side] for f in frames[:c["ply"]+1]]
        assert observation(b,b.turn)==views[-1] and row["roots"] and len(row["roots"])<=32
        ordinary.append(dict(id=c["id"],actions=c["actions"],seed=c["seed"],opening=c["opening"],side=side,
                             ply=c["ply"],views=views,roots=row["roots"],group=c["group"]))
        oracle[c["id"]]=b.fen(en_passant="fen")
    folder=ROOT/"results/local-survival-actor-inputs-2026-11-18-v1"
    folder.mkdir(exist_ok=False)
    for name,v in (("ordinary",ordinary),("oracle",oracle),("sources",dict(pins=sources,excluded=skipped))):
        save(folder/(name+".json"),v)
    files=[Path(__file__),DESIGN,*folder.glob("*.json"),ROOT/d["model"],ROOT/"benchmarks/full_belief/rollout_budget.py",
           ROOT/"benchmarks/compute_slot.py",ROOT/"benchmarks/submission_composition/study.py",ROOT/"research/full_menu_player.py",
           ROOT/"vendor/mit-starter/referee.py",ROOT/"vendor/mit-starter/uniform_random.py"]
    p=dict(id=d["id"],output="results/"+d["id"],inputs=str(folder.relative_to(ROOT)),method=d,
           hashes={str(f.relative_to(ROOT)):sha(f) for f in files})
    save(ROOT/"benchmarks/plans"/(d["id"]+".json"),p)


def simulate(task):
    row,is_oracle,policy,d=task
    started=time.perf_counter()
    cls=ConservativeSeat if policy=="shield" else Seat
    side=row["side"]=="white"
    actions=list(map(chess.Move.from_uci,row["actions"]))
    focal=cls(side)
    for view in row["views"]:focal.see(view)
    assert set(actions)<=set(focal.tracker.legal_moves())
    rng=random.Random(d["workerSeed"]+row["seed"]*7)
    # Retain the original indexed sampling order even in oracle arms.
    order=[]
    roots=row["roots"]
    cache={}
    first=None
    timed=(0,0)
    counts=Counter()
    totals=np.zeros(2)
    ends=np.zeros(2,int)
    for i in range(d["pairs"]):
        if not order:
            order=list(range(len(roots)));rng.shuffle(order)
        slot=order.pop()
        fen=row["oracle"] if is_oracle else roots[slot]
        if fen not in cache:
            board=FowBoard(fen)
            assert board.turn==side and observation(board,side)==row["views"][-1]
            other=cls(not side,board.castling_rights&board.occupied_co[not side])
            other.see(observation(board,not side))
            cache[fen]=(board,{side:focal,not side:other})
        board,seats=cache[fen]
        stream=rng.getrandbits(64)
        for j in ((0,1) if i%2==0 else (1,0)):
            value,steps,terminal=line(MODEL,board,seats,actions[j],row["ply"],6,stream,float("inf"))
            totals[j]+=value;ends[j]+=terminal
            counts["plies"]+=steps
        elapsed=time.perf_counter()-started
        move=int(totals[1]-totals[0]>.03*(i+1))
        if i==0:first=move
        if elapsed<=.395:timed=(i+1,move)
    return dict(id=row["id"],seed=row["seed"],group=row["group"],opening=row["opening"],policy=policy,oracle=is_oracle,
                pairs=d["pairs"],terminal=ends.tolist(),values=(totals/d["pairs"]).tolist(),timedPairs=timed[0],
                move=timed[1],first=first,elapsed=elapsed,plies=counts["plies"])


def init(model):
    global MODEL
    MODEL=Player(model)


def run(path):
    p=read(path);d=p["method"]
    out=ROOT/p["output"];folder=ROOT/p["inputs"]
    with compute_slot(p["id"]):
        assert all(sha(ROOT/f)==h for f,h in p["hashes"].items())
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        try:
            ordinary=read(folder/"ordinary.json")
            cpus=sorted(os.sched_getaffinity(0))
            workers=min(24,len(cpus))
            save(out/"hardware.json",dict(cpus=cpus,workers=workers,gpus=0,load=os.getloadavg()))
            with ProcessPoolExecutor(workers,initializer=init,initargs=(ROOT/d["model"],)) as pool:
                seals={}
                for name in ("private","oracle"):
                    oracle=name=="oracle"
                    cases=ordinary
                    if oracle:
                        assert sha(out/"private.json")==seals["private"]
                        truth=read(folder/"oracle.json")
                        cases=[dict(r,oracle=truth[r["id"]]) for r in ordinary]
                    tasks=[(r,oracle,k,d) for r in cases for k in ("ordinary","shield")]
                    random.Random(d["workerSeed"]).shuffle(tasks)
                    rows=list(pool.map(simulate,tasks))
                    save(out/(name+".json"),rows)
                    seals[name]=sha(out/(name+".json"))
            save(out/"seal.json",dict(arms=seals,plan=sha(path),cases=len(ordinary),model=sha(ROOT/d["model"])))
            print("sealed",seals,flush=True)
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)));raise

if __name__=="__main__":
    if sys.argv[1]=="register":register()
    else:run(Path(sys.argv[1]))
