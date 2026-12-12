"""Full-game private rollout and official-wire verification for four-turn goal policies."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import FowBoard,fow_moves,observation,outcome,position_key,run_match
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.plan_returns.terminal_selfplay import audited_scores
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.observable_goal_player import GoalPlayer,GoalSeat,achievement
from research.private_action_returns import Returns
from research.terminal_plan_player import load

PLAN=ROOT/"benchmarks/plans/private-goal-policy-2026-11-16-v1.json"


def play(candidate,defender,white):
    seats={white:candidate,not white:defender}
    clocks=[180.,180.];pending=[0.,0.]
    board=FowBoard();rep=Counter({position_key(board):1})
    moves=[];charges=[];segments=[];part=[]
    previous=None
    while True:
        terminal=outcome(board,rep)
        if previous is not None:
            before,move=previous
            delivered=before if terminal else observation(board,white)
            part.append(achievement(before,delivered,move,white))
            if len(part)==4 or terminal:
                segments.append((candidate.choices[-1][1],next((e for e in part if e!=4),4)))
                part=[]
            previous=None
        if terminal:
            if part:
                segments.append((candidate.choices[-1][1],next((e for e in part if e!=4),4)))
            result,reason=terminal
            points=.5 if result=="1/2-1/2" else float((result=="1-0")==white)
            assert len(segments)==(len(candidate.choices)+3)//4
            return dict(result=result,reason=reason,points=points,moves=moves,charges=charges,clocks=clocks,segments=segments)
        if len(moves)>=800:
            raise RuntimeError("Registered game reached the ply limit")
        views={}
        for side,actor in seats.items():
            views[side]=observation(board,side)
            start=time.monotonic()
            actor.history.observe(views[side]);pending[int(not side)]+=time.monotonic()-start
        side=board.turn;actor=seats[side];i=int(not side)
        start=time.monotonic()
        move,legal=actor.choose()
        actor.history.tracker.record_move(move)
        elapsed=time.monotonic()-start+pending[i]
        assert elapsed<clocks[i] and set(legal)==set(fow_moves(board)) and move in legal
        if side==white:
            previous=(views[side],move)
        pending[i]=0.
        clocks[i]+=2.-elapsed
        moves.append(move.uci());charges.append(elapsed)
        board.push(move);rep[position_key(board)]+=1


def group(spec):
    fit,arm,opponent=spec
    p=read(PLAN);out=ROOT/p["output"]
    encoder=Player(ROOT/p["encoder"]);w=load(ROOT/p["rewardDefender"])
    target=Returns(ROOT/read(ROOT/p["defenderPlan"])["returns"])
    model=GoalPlayer(out/f"policy-{fit}.npz")
    path=out/f"games-{fit}-{arm}-{opponent}.jsonl"
    with path.open("x") as stream:
        for pair in range(p["pairs"]):
            seed=p["gameSeed"]+10000*p["seeds"].index(fit)+8*pair+4*int(opponent=="factored")
            for white in (False,True):
                a=seed+int(white);b=a+2
                candidate=GoalSeat(white,encoder,model,arm,a,p["temperature"])
                rival=Seat(not white,encoder,np.random.default_rng(b),"plan" if opponent=="reward" else "factored",weights=w,returns=target)
                row=play(candidate,rival,white)
                stream.write(json.dumps(dict(pair=pair,white=white,seeds=[a,b],**row))+"\n")
                stream.flush()
    scores,stats=audited_scores(path)
    assert len(scores)==2*p["pairs"]
    return dict(points=sum(scores.values()),file=path.name,**stats)


def wire(arm,fit,seed):
    p=read(PLAN)
    assert sys.stdin.readline().strip()=="fow"
    side,bank,inc=sys.stdin.readline().split()
    assert side in ("w","b") and float(bank)>0 and float(inc)>=0
    seat=GoalSeat(side=="w",Player(ROOT/p["encoder"]),GoalPlayer(ROOT/p["output"]/f"policy-{fit}.npz"),arm,seed,p["temperature"])
    print("ready",flush=True)
    for line in sys.stdin:
        text=line.strip()
        if text in ("quit",""):
            break
        if len(text)==64 and set(text)<=set("?-PNBRQKpnbrqk"):
            seat.history.observe(text)
        else:
            assert float(text)>0
            move,_=seat.choose();seat.history.tracker.record_move(move)
            print("move "+move.uci(),flush=True)


def external_parity(p,out):
    fit=p["seeds"][0]
    path=out/f"games-{fit}-return-reward.jsonl"
    with path.open() as stream:
        for _ in range(2):
            expected=json.loads(next(stream));a,b=expected["seeds"]
            player=[sys.executable,"-B",str(Path(__file__).resolve()),"--actor","return","--fit",str(fit),"--seed",str(a)]
            defender=[sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/terminal_player.py"),
                      "--encoder",str(ROOT/p["encoder"]),"--checkpoint",str(ROOT/p["rewardDefender"]),"--seed",str(b)]
            white,black=(player,defender) if expected["white"] else (defender,player)
            replay=run_match(white,black,base=180,increment=2,max_plies=800)
            save(out/("wire-"+str(expected["white"])+".json"),replay)
            assert not replay.get("failedSide") and replay["result"]==expected["result"]
            assert [f["move"] for f in replay["frames"][1:]]==expected["moves"]


def main():
    p=read(PLAN);out=ROOT/p["output"]
    inputs=read(out/"inputs.json")
    for f,value in inputs.items():
        assert sha(ROOT/f)==value
    fits=read(out/"fit.json")
    assets=[Path(__file__).resolve(),ROOT/"benchmarks/plan_returns/terminal_player.py",ROOT/"benchmarks/plan_returns/terminal_selfplay.py",
            ROOT/"research/terminal_plan_player.py",ROOT/"research/four_turn_private_policy.py",ROOT/p["rewardDefender"],
            ROOT/p["defenderPlan"],ROOT/read(ROOT/p["defenderPlan"])["returns"]]
    pins={str(f.relative_to(ROOT)):sha(f) for f in assets}
    for seed in p["seeds"]:
        path=out/f"policy-{seed}.npz"
        assert sha(path)==fits[str(seed)]["sha256"];pins[str(path.relative_to(ROOT))]=sha(path)
    assert not (out/"game-pins.json").exists()
    save(out/"game-pins.json",pins)
    specs=[(seed,arm,d) for seed in p["seeds"] for d in ("reward","factored") for arm in p["arms"]]
    with ProcessPoolExecutor(4) as pool:
        stats=list(pool.map(group,specs))
    external_parity(p,out)
    scores={};segments={};arm_stats={};deltas=[];passed=True
    for (seed,arm,d),stat in zip(specs,stats,strict=True):
        key=f"{seed}-{arm}-{d}";arm_stats[key]=stat
        rows=[json.loads(l) for l in (out/stat["file"]).open()]
        totals=Counter((expected,actual) for row in rows for expected,actual in row["segments"])
        segments[key]={str(k):v for k,v in totals.items()}
        pairs=defaultdict(list)
        for r in rows:
            pairs[r["pair"]].append(r["points"])
        assert len(pairs)==p["pairs"] and all(len(x)==2 for x in pairs.values())
        scores[seed,arm,d]=np.array([np.mean(pairs[i]) for i in range(p["pairs"])])
    for seed in p["seeds"]:
        for d in ("reward","factored"):
            gain=scores[seed,"return",d]-scores[seed,"marginal",d]
            deltas.append(gain)
            passed &= gain.mean()>0
            if seed==p["seeds"][0]:
                target=scores[seed,"return",d].mean()
                passed &= target>=.5 and target>=scores[seed,"persistent",d].mean()
    rng=np.random.default_rng(p["gameSeed"]+101)
    boots=np.mean([x[rng.integers(len(x),size=(10000,len(x)))].mean(1) for x in deltas],axis=0)
    ci=np.quantile(boots,[.025,.975])
    assert all(sha(ROOT/f)==v for f,v in pins.items())
    report=dict(completed=len(stats)*2*p["pairs"],forfeits=0,panels=arm_stats,goalRealizations=segments,
                returnMinusMarginal=float(np.mean(deltas)),paired95=ci.tolist(),nativeScreenEligible=bool(passed and ci[0]>0))
    save(out/"game-review.json",report);print(json.dumps({k:v for k,v in report.items() if k!="goalRealizations"}))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--actor");ap.add_argument("--fit",type=int);ap.add_argument("--seed",type=int)
    args=ap.parse_args()
    if args.actor:
        wire(args.actor,args.fit,args.seed)
    else:
        with compute_slot("play four-turn observable-goal population games"):main()
