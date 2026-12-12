"""Update the move-generating policies themselves with paired terminal Monte Carlo returns."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import FowBoard,fow_moves,observation,outcome,position_key,run_match
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.private_action_returns import ActionMenu,Returns
from research.terminal_plan_player import TerminalPlanPlayer,distribution,load


def make_game(encoder, returns, weights, rival, defender, white, seeds, prefix, learn):
    actors = {white:Seat(white,encoder,np.random.default_rng(seeds[0]),"plan",weights=weights,learning=learn),
              not white:Seat(not white,encoder,np.random.default_rng(seeds[1]),defender,weights=rival,returns=returns)}
    board=FowBoard()
    repetitions=Counter({position_key(board):1})
    clocks=[180.,180.]
    moves=[]
    charges=[]
    for actor in actors.values():
        actor.history.observe(observation(board,actor.history.white))
    def push(m):
        actors[board.turn].history.tracker.record_move(m)
        board.push(m)
        repetitions[position_key(board)]+=1
        for side,actor in actors.items():
            actor.history.observe(observation(board,side))
    for action,elapsed in prefix:
        seat=int(not board.turn)
        m=board.parse_uci(action)
        assert m in fow_moves(board) and outcome(board,repetitions) is None and 0<=elapsed<clocks[seat]
        clocks[seat]+=2.-elapsed
        push(m)
    while True:
        terminal=outcome(board,repetitions)
        if terminal:
            winner,reason=terminal
            points=.5 if winner=="1/2-1/2" else float((winner=="1-0")==white)
            return dict(points=points,moves=moves,charges=charges,result=winner,reason=reason,clocks=clocks),actors[white].policy.grad
        if len(moves)>=800:
            raise RuntimeError("Unfinished game at registered horizon")
        actor=actors[board.turn]
        i=int(not board.turn)
        tic=time.monotonic()
        move,legal=actor.choose()
        charge=time.monotonic()-tic
        assert set(legal)==set(fow_moves(board)) and move in legal
        if charge>=clocks[i]:
            raise RuntimeError("Clock loss; stop and count")
        clocks[i]+=2.-charge
        moves.append(move.uci())
        charges.append(charge)
        push(move)


def archive(w):
    return dict(persistent=True,weights={k:v.tolist() for k,v in w.items()})


def train(arg):
    p,seed=arg
    dest=ROOT/p["output"]/str(seed)
    dest.mkdir()
    encoder=Player(ROOT/p["encoder"])
    returns=Returns(ROOT/p["returns"])
    start=load(ROOT/p["initial"])
    weights={k:v.copy() for k,v in start.items()}
    moment={k:np.zeros_like(v) for k,v in weights.items()}
    second={k:v.copy() for k,v in moment.items()}
    rng=random.Random(seed)
    origins=list(p["origins"])
    rng.shuffle(origins)
    cursor=0
    step=0
    stats=[]
    with (dest/"training-games.jsonl").open("x") as stream:
        for epoch in range(p["rounds"]):
            lagged={k:v.copy() for k,v in weights.items()}
            counted=Counter()
            for batch in range(p["groupsPerRound"]//p["batchGroups"]):
                gradient={k:np.zeros_like(v) for k,v in weights.items()}
                for j in range(p["batchGroups"]):
                    group=batch*p["batchGroups"]+j
                    white=bool(group%2)
                    defender=("frozen","lagged","prior")[(group+epoch)%3]
                    origin=None
                    if group%4 != epoch%4:
                        origin=origins[cursor%len(origins)]
                        cursor+=1
                    prefix=p["origins"][origin]["prefix"] if origin is not None else []
                    rival=lagged if defender=="lagged" else start
                    mode="prior" if defender=="prior" else "plan"
                    branches=[]
                    for rep in range(2):
                        seeds=[rng.randrange(2**60),rng.randrange(2**60)]
                        record,g=make_game(encoder,returns,weights,rival,mode,white,seeds,prefix,True)
                        stream.write(json.dumps(dict(epoch=epoch,group=group,rep=rep,white=white,origin=origin,
                                                     defender=defender,seeds=seeds,**record))+"\n")
                        branches.append((record["points"],g))
                        counted["games"]+=1
                        counted["points"]+=record["points"]
                        counted["plies"]+=len(record["moves"])
                    (a,ga),(b,gb)=branches
                    counted["unequalPairs"]+=int(a!=b)
                    for k in gradient:
                        gradient[k]+=(a-b)*(ga[k]-gb[k])/(2*p["batchGroups"])
                norm=np.sqrt(sum((v*v).sum() for v in gradient.values()))
                assert np.isfinite(norm)
                step+=1
                for k in weights:
                    g=gradient[k]*min(1.,1./max(1e-12,norm))
                    moment[k]=.9*moment[k]+.1*g
                    second[k]=.999*second[k]+.001*g*g
                    weights[k]+=p["lr"]*(moment[k]/(1-.9**step))/(np.sqrt(second[k]/(1-.999**step))+1e-8)
                    assert np.isfinite(weights[k]).all()
            stats.append(dict(round=epoch,**counted))
            stream.flush()
            save(dest/f"round-{epoch}.json",stats[-1])
    save(dest/"player.json",archive(weights))
    back=load(dest/"player.json")
    assert all(np.array_equal(back[k],weights[k]) for k in weights)
    return dict(seed=seed,rounds=stats,sha256=sha(dest/"player.json"))


def evaluate(arg):
    p,team,opponent=arg
    encoder=Player(ROOT/p["encoder"])
    returns=Returns(ROOT/p["returns"])
    initial=load(ROOT/p["initial"])
    dest=ROOT/p["output"]
    weights=initial if team=="imitation" else load(dest/team/"player.json")
    path=dest/f"eval-{team}-{opponent}.jsonl"
    with path.open("x") as stream:
        for pair in range(p["pairs"]):
            seed=p["evalSeed"]+8*pair+4*int(opponent=="factored")
            for white in (False,True):
                seeds=[seed+int(white),seed+2+int(white)]
                row,_=make_game(encoder,returns,weights,initial,"plan" if opponent=="imitation" else "factored",
                                white,seeds,[],False)
                stream.write(json.dumps(dict(pair=pair,white=white,seeds=seeds,**row))+"\n")
    return path.name


def audited_scores(path):
    values={}
    reasons=Counter()
    plies=0
    for line in path.open():
        row=json.loads(line)
        board=FowBoard()
        reps=Counter({position_key(board):1})
        clocks=[180.,180.]
        for move,elapsed in zip(row["moves"],row["charges"],strict=True):
            assert outcome(board,reps) is None
            action=board.parse_uci(move)
            assert action in fow_moves(board)
            who=int(not board.turn)
            assert 0<=elapsed<clocks[who]
            clocks[who]+=2.-elapsed
            board.push(action)
            reps[position_key(board)]+=1
        assert outcome(board,reps)==(row["result"],row["reason"]) and clocks==row["clocks"]
        v=.5 if row["result"]=="1/2-1/2" else float((row["result"]=="1-0")==row["white"])
        key=row["pair"],row["white"]
        assert v==row["points"] and key not in values
        values[key]=v
        reasons[row["reason"]]+=1
        plies+=len(row["moves"])
    return values,dict(plies=plies,reasons=dict(reasons))


def review(p,out,trained):
    scores={}
    audit={}
    for name in ["imitation"]+[str(seed) for seed in p["seeds"]]:
        for defender in p["defenders"]:
            a,n=audited_scores(out/f"eval-{name}-{defender}.jsonl")
            assert len(a)==2*p["pairs"]
            scores[name,defender]=a
            audit[name+" vs "+defender]=dict(points=sum(a.values()),denominator=len(a),**n)
    gate=True
    diffs=[]
    for defender in p["defenders"]:
        control=scores["imitation",defender]
        by_seed=[]
        for seed in p["seeds"]:
            actor=scores[str(seed),defender]
            delta=np.asarray([np.mean([actor[g,w]-control[g,w] for w in (False,True)]) for g in range(p["pairs"])])
            gate &= delta.mean()>=0
            by_seed.append(delta)
        gain=np.mean(by_seed,axis=0)
        gate &= gain.mean()>=.05
        diffs.append(gain)
    # Distinct seeds for each opponent; cluster colors, initializations and controls within seed-pair.
    rng=np.random.default_rng(p["evalSeed"])
    boots=np.mean([g[rng.integers(len(g),size=(10000,len(g)))].mean(axis=1) for g in diffs],axis=0)
    ci=np.quantile(boots,[.025,.975])
    gate &= ci[0]>0
    return dict(training=trained,scoredGames=sum(r["denominator"] for r in audit.values()),matches=audit,
                scoreGainByOpponent=dict(zip(p["defenders"],[float(g.mean()) for g in diffs])),
                pooledPaired95=ci.tolist(),earnedNativeBenchmark=bool(gate))


def gradient_check(weights):
    """Directional finite differences for fixed sampled actions and two private plan blocks."""
    gen=np.random.default_rng(17007315)
    actor=TerminalPlanPlayer(weights,gen,learn=True)
    observations=[]
    for t in range(6):
        features=gen.normal(size=(4,weights["hidden.weight"].shape[1]))
        menu=ActionMenu(features,gen.normal(size=4),np.array([True,True,t!=0,t==5]),np.ones(4))
        state=gen.normal(size=weights["mix.weight"].shape[1])
        chosen=actor.choose(state,menu)
        allowed=np.flatnonzero(~menu.certain)
        if not len(allowed):allowed=np.arange(4)
        assert chosen in allowed
        observations.append((state,features,menu.prior,allowed,chosen,actor.option))
    assert len({v[-1] for v in observations[:4]})==1
    def score(w):
        total=0.
        for i,(state,features,prior,allowed,chosen,k) in enumerate(observations):
            if i%4==0:total+=np.log(distribution(w["mix.weight"]@state+w["mix.bias"])[k])
            hidden=np.maximum(0.,features@w["hidden.weight"].T+w["hidden.bias"])
            prob=distribution((prior+hidden@w["scores.weight"][k]+w["scores.bias"][k])[allowed])
            total+=np.log(prob[np.flatnonzero(allowed==chosen)[0]])
        return total
    differences={}
    for name,arr in weights.items():
        direction=gen.normal(size=arr.shape)
        direction/=np.linalg.norm(direction)
        step=1e-5
        numerical=(score(dict(weights,**{name:arr+step*direction}))-score(dict(weights,**{name:arr-step*direction})))/(2*step)
        analytic=float(np.sum(actor.grad[name]*direction))
        differences[name]=abs(analytic-numerical)
        assert differences[name]<2e-6,(name,analytic,numerical)
    return differences


def wire_check(p,out):
    # Replay a paired from-opening result through two real subprocesses and the tournament referee.
    team=str(p["seeds"][0])
    expected=next(json.loads(l) for l in (out/f"eval-{team}-imitation.jsonl").open() if json.loads(l)["white"])
    def cmd(model,seed):
        return [sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/terminal_player.py"),"--encoder",str(ROOT/p["encoder"]),
                "--checkpoint",str(model),"--seed",str(seed)]
    a,b=expected["seeds"]
    replay=run_match(cmd(out/team/"player.json",a),cmd(ROOT/p["initial"],b),base=180,increment=2,max_plies=800,
                     match_id="terminal-plan-wire",white_name=team,black_name="imitation")
    save(out/"wire-replay.json",replay)
    assert not replay.get("failedSide") and replay["result"]==expected["result"] and replay["reason"]==expected["reason"]
    assert [f["move"] for f in replay["frames"][1:]]==expected["moves"]
    return dict(plies=len(expected["moves"]),points=expected["points"],result=replay["result"],completeMoveParity=True)


def main(path):
    p=read(path)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    for name,digest in p["hashes"].items():
        assert sha(ROOT/name)==digest,name
    save(out/"gradient-check.json",gradient_check(load(ROOT/p["initial"])))
    with ProcessPoolExecutor(max_workers=2) as pool:
        trained=list(pool.map(train,[(p,s) for s in p["seeds"]]))
    save(out/"checkpoint-seal.json",trained)
    tasks=[(p,team,opp) for team in ["imitation"]+[str(s) for s in p["seeds"]] for opp in p["defenders"]]
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(evaluate,tasks))
    report=review(p,out,trained)
    report["wireParity"]=wire_check(p,out)
    for name,digest in p["hashes"].items():
        assert sha(ROOT/name)==digest,name
    save(out/"review.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="training"}),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    args=parser.parse_args()
    with compute_slot("terminal-reward four-turn policy self-play"):
        main(args.plan)
