"""Clocked population games for spatial action policies with fixed rank probabilities."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns import terminal_selfplay as games
from benchmarks.plan_returns.filter_games import ARMS, OPPONENTS, FilterSeat
from benchmarks.plan_returns.rank_mass import transfer
from benchmarks.plan_returns.spatial_study import PLAN, baselines
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.submission_composition.study import read, save, sha
from research.private_action_returns import Returns
from research.spatial_belief_player import SpatialPolicy, actions, planes, priors
from research.terminal_plan_player import load
from referee import run_match


class PlayerSeat(FilterSeat):
    def __init__(self,side,encoder,rng,learned,policy,arm,p,model):
        super().__init__(side,encoder,rng,learned,policy,arm,dict(floorMixture=.002,survivalMultiplier=0))
        self.model = model

    def choose(self):
        h = self.history
        moves = sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
        eligible,mix,probs = priors(h,self.encoder,self.policy.w,moves)
        if self.policy.turn == 0:
            self.policy.option = int(self.policy.rng.choice(len(mix),p=mix))
        self.policy.turn = (self.policy.turn+1)%4
        probs = probs[self.policy.option]
        offer = actions(h.view,[moves[i] for i in eligible],h.white)
        correction = self.model.values(planes(self.filter),offer)[:,0]
        rank = np.log(np.maximum(probs,1e-12)) + correction
        self.turns += 1
        self.changes += np.argmax(rank)!=np.argmax(probs)
        idx = self.policy.rng.choice(len(eligible),p=transfer(rank,probs))
        return moves[eligible[idx]],moves


def get_model(p,arm):
    path = ROOT/p["output"]/(arm+".npz")
    assert sha(path)==read(path.parent/"seal.json")["training"][arm]["sha256"]
    return SpatialPolicy(path)


def group(args):
    arm,d = args
    p = read(PLAN)
    out = ROOT/p["output"]
    enc,w,learned = baselines()
    old = read(ROOT/"benchmarks/plans/terminal-plan-selfplay-2026-11-16-v1.json")
    rival = load(ROOT/old["initial"])
    returns = Returns(ROOT/old["returns"])
    net = None if arm=="starting" else get_model(p,arm)
    with (out/f"{arm}-{d}.jsonl").open("x") as f:
        for pair in range(32):
            for white in (False,True):
                seed = p["gameSeed"] + 8*pair + int(white) + 4*int(d=="factored")
                seats = []
                def factory(side,encoder,rng,mode,**kw):
                    if side!=white or net is None:
                        return Seat(side,encoder,rng,mode,**kw)
                    seat = PlayerSeat(side,encoder,rng,learned,w,arm,p,net)
                    seats.append(seat)
                    return seat
                with patch.object(games,"Seat",factory):
                    row,_ = games.make_game(enc,returns,w,rival,"plan" if d=="imitation" else "factored",
                                            white,[seed,seed+2],[],False)
                f.write(json.dumps(dict(white=white,pair=pair,seeds=[seed,seed+2],
                                        topChanges=int(seats[0].changes) if seats else 0,**row))+"\n")
                f.flush()


def wire(arm,seed):
    p = read(PLAN)
    enc,w,learned = baselines()
    model = get_model(p,arm)
    assert sys.stdin.readline().strip()=="fow"
    side,bank,inc = sys.stdin.readline().split()
    assert side in ("w","b") and float(bank)>0 and float(inc)>=0
    seat = PlayerSeat(side=="w",enc,np.random.default_rng(seed),learned,w,arm,p,model)
    print("ready",flush=True)
    for line in sys.stdin:
        text = line.strip()
        if text in ("","quit"):return
        if len(text)==64:seat.history.observe(text)
        else:
            assert float(text)>0
            move,_ = seat.choose()
            seat.history.tracker.record_move(move)
            print("move "+move.uci(),flush=True)


def main():
    p = read(PLAN)
    out = ROOT/p["output"]
    if not read(out/"review.json")["gate"]:
        print("Offline gate closed")
        return
    for name,digest in read(out/"seal.json")["sources"].items():assert sha(ROOT/name)==digest
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(group,[(a,d) for a in ARMS for d in OPPONENTS]))
    panels = {}
    deltas = []
    success = True
    for d in OPPONENTS:
        paired = {}
        for arm in ARMS:
            scores,_ = games.audited_scores(out/f"{arm}-{d}.jsonl")
            assert len(scores)==64
            paired[arm] = np.array([(scores[i,True]+scores[i,False])/2 for i in range(32)])
        panels[d] = {k:float(2*v.sum()) for k,v in paired.items()}
        for a in ("starting","current"):
            success &= (paired["recurrent"]-paired[a]).mean()>=.05
        deltas.append(paired["recurrent"]-paired["starting"])
    rng = np.random.default_rng(p["bootstrapSeed"])
    ci = np.quantile(np.mean([v[rng.integers(32,size=(10000,32))].mean(1) for v in deltas],axis=0),[.025,.975])
    old = read(ROOT/"benchmarks/plans/terminal-plan-selfplay-2026-11-16-v1.json")
    expected = next(json.loads(l) for l in (out/"recurrent-imitation.jsonl").open() if json.loads(l)["white"])
    a,b = expected["seeds"]
    replay = run_match([sys.executable,"-B",str(Path(__file__)),"--actor","recurrent","--seed",str(a)],
           [sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/terminal_player.py"),"--encoder",str(ROOT/old["encoder"]),
            "--checkpoint",str(ROOT/old["initial"]),"--seed",str(b)],base=180,increment=2,max_plies=800,
            match_id="spatial-wire",white_name="spatial",black_name="imitation")
    save(out/"wire-replay.json",replay)
    assert not replay.get("failedSide") and expected["result"]==replay["result"]
    assert [f["move"] for f in replay["frames"][1:]] == expected["moves"]
    save(out/"game-review.json",dict(completed=384,pointsOf64=panels,paired95=ci.tolist(),nativeEligible=bool(success and ci[0]>0)))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--actor",choices=("current","recurrent"));ap.add_argument("--seed",type=int)
    a=ap.parse_args()
    if a.actor:wire(a.actor,a.seed)
    else:
        with compute_slot("play posterior-conditioned spatial players"):main()
