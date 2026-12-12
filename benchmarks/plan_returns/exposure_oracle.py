"""Simulator-only causal comparison of exact danger information and how actions are sampled."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import time
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets, weights
from benchmarks.plan_returns.filter_games import inputs
from benchmarks.plan_returns.rank_mass import transfer
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.plan_returns.terminal_selfplay import audited_scores
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.private_action_returns import Returns
from research.private_move_filter import MoveFilter
from research.spatial_belief_player import priors
from research.terminal_plan_player import load

PLAN = ROOT/"benchmarks/plans/king-exposure-oracle-2026-11-16-v1.json"


def play(arm, defender, white, seed, encoder, w, imitation, returns, fit):
    who = int(not white)
    rng = np.random.default_rng(seed)
    own = Seat(white,encoder,rng,"plan",weights=w)
    rival = Seat(not white,encoder,np.random.default_rng(seed+2),"plan" if defender=="imitation" else "factored",
                 weights=imitation,returns=returns)
    tracker = MoveFilter(white,fit,True)
    board = FowBoard()
    repetitions = Counter({position_key(board):1})
    counts = Counter()
    moves,charges,trace = [],[],[]
    clocks = [180.,180.]
    option = None
    while True:
        terminal = outcome(board,repetitions)
        if terminal is not None:break
        if len(moves)>=800:raise RuntimeError("Censored diagnostic")
        for seat in [own,rival]:
            seat.history.observe(observation(board,seat.history.white))
        tracker.observe(own.history.tracker.current)
        before = time.monotonic()
        if board.turn==white:
            h = own.history
            menu = sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
            eligible,mix,options = priors(h,encoder,w,menu)
            if counts["ownTurns"]%4==0:
                option = int(rng.choice(len(mix),p=mix))
            core = options[option].copy()
            offers = [menu[i] for i in eligible]
            est = tracker.risk(offers)
            rankings = np.log(np.maximum(core,1e-12)) + 2*np.log(np.maximum(1.-est,1e-8))
            private = transfer(rankings,core)
            # All private scores and legal options are fixed. The isolated
            # simulator intervention sees only one immediate-danger bit per move.
            truth = targets(board,offers).astype(bool)
            if arm=="starting":
                used = core
            elif arm=="private":
                used = private
            elif arm=="oracleRank":
                used = transfer(np.log(np.maximum(core,1e-12)) + 2*np.log(np.maximum(1.-truth.astype(float),1e-8)),core)
            elif arm=="oracleVeto":
                allowed = ~truth if not truth.all() else np.ones_like(truth)
                used = core * allowed
                used /= used.sum()
            else:raise ValueError(arm)
            i = int(rng.choice(len(used),p=used))
            chosen = offers[i]
            if truth.all():
                assert targets(board,menu).all()
            if truth[i] and not truth.all():
                counts["avoidableKingLoss"]+=1
            if truth.all():counts["forcedKingLoss"]+=1
            if truth.any() and not truth.all():
                counts["mixedRiskTurns"]+=1
                counts["unsafeMassAcrossMixedTurns"]+=float(used[truth].sum())
            counts["ownTurns"]+=1
            trace.append([len(moves),int(truth[i]),int(truth.all()),float(used[truth].sum()),float(est[i])])
            tracker.record_move(chosen)
            own.history.tracker.record_move(chosen)
        else:
            chosen,menu = rival.choose()
            rival.history.tracker.record_move(chosen)
        assert set(menu)==set(fow_moves(board)) and chosen in menu
        elapsed = time.monotonic()-before
        i = int(not board.turn)
        assert 0<=elapsed<clocks[i]
        clocks[i]+=2-elapsed
        charges.append(elapsed);moves.append(chosen.uci())
        board.push(chosen);repetitions[position_key(board)]+=1
    result,reason=terminal
    points=.5 if result=="1/2-1/2" else float((result=="1-0")==white)
    if points==0 and reason=="King capturable":
        assert counts["avoidableKingLoss"]+counts["forcedKingLoss"]==1
    return dict(points=points,moves=moves,charges=charges,result=result,reason=reason,clocks=clocks,
                counts=dict(counts),privateSeat=who,decisions=trace)


def arm_games(task):
    arm,defender = task
    p=read(PLAN); folder=ROOT/p["output"]
    earlier=read(ROOT/"benchmarks/plans/private-move-filter-2026-11-16-v1.json")
    _,base,checkpoint=inputs(earlier)
    enc,w=Player(ROOT/base["encoder"]),load(checkpoint)
    imitation,returns=load(ROOT/base["initial"]),Returns(ROOT/base["returns"])
    fit=weights(ROOT/p["filter"])
    with (folder/f"{arm}-{defender}.jsonl").open("x") as f:
        for pair in range(p["pairs"]):
            for white in (False,True):
                seed=p["seed"]+8*pair+4*int(defender=="factored")+int(white)
                r=play(arm,defender,white,seed,enc,w,imitation,returns,fit)
                f.write(json.dumps(dict(pair=pair,white=white,seed=seed,**r))+"\n")
                f.flush()


def main():
    p=read(PLAN);folder=ROOT/p["output"];folder.mkdir(exist_ok=False)
    assert sha(ROOT/p["filter"])==p["filterSha256"]
    save(folder/"protocol.json",p)
    paths=[PLAN,Path(__file__),ROOT/"benchmarks/plan_returns/filter_fit.py",ROOT/"research/private_move_filter.py",
           ROOT/"research/spatial_belief_player.py",ROOT/"benchmarks/plan_returns/terminal_selfplay.py"]
    save(folder/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in paths})
    with ProcessPoolExecutor(4) as pool:list(pool.map(arm_games,[(a,d) for a in p["arms"] for d in p["defenders"]]))
    results={}
    effects={}
    for defender in p["defenders"]:
        values={};table={}
        for arm in p["arms"]:
            path=folder/f"{arm}-{defender}.jsonl"
            rows,stats=audited_scores(path);counts=Counter()
            assert len(rows)==p["pairs"]*2
            for s in path.open():
                record=json.loads(s);counts.update(record["counts"])
            values[arm]=np.array([(rows[i,True]+rows[i,False])/2 for i in range(p["pairs"])])
            table[arm]=dict(points=sum(rows.values()),avoidable=counts["avoidableKingLoss"],forced=counts["forcedKingLoss"],
                mixedRiskTurns=counts["mixedRiskTurns"],meanUnsafeMass=counts["unsafeMassAcrossMixedTurns"]/max(1,counts["mixedRiskTurns"]),
                **stats)
        effects[defender]=values["oracleVeto"]-values["private"]
        results[defender]=table
    rng=np.random.default_rng(p["bootstrapSeed"])
    samples=np.mean([v[rng.integers(len(v),size=(12000,len(v)))].mean(1) for v in effects.values()],axis=0)
    lo,hi=np.quantile(samples,[.025,.975])
    passed=all(d.mean()>=.10 for d in effects.values()) and lo>0
    half=all(t["oracleRank"]["points"]-t["private"]["points"] < .5*(t["oracleVeto"]["points"]-t["private"]["points"])
             for t in results.values())
    save(folder/"review.json",dict(games=512,scores=results,vetoVsPrivatePaired95=[lo,hi],vetoMaterial=bool(passed),
         rankClosedUnderHalfBoth=bool(half),deploymentEligible=False))
    print(json.dumps(read(folder/"review.json")),flush=True)


if __name__=="__main__":
    with compute_slot("simulator experiment on the value of exact action-risk information"):main()
