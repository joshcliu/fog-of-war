"""Separate learned ordering from learned concentration in full private-policy games."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns import terminal_selfplay as games
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.private_action_returns import Returns
from research.terminal_plan_player import distribution,load


def transfer(order, mass):
    by_rank=np.argsort(-order,kind="stable")
    out=np.empty_like(mass)
    out[by_rank]=np.sort(mass)[::-1]
    assert abs(out.sum()-1)<1e-9
    return out


class MixedPlan:
    def __init__(self, order, mass, rng):
        self.order=order
        self.mass=mass
        self.rng=rng
        self.option=None
        self.turn=0
        self.grad=None

    def choose(self,state,menu):
        if self.turn==0:
            mix=[distribution(w["mix.weight"]@state+w["mix.bias"]) for w in (self.order,self.mass)]
            self.option=int(self.rng.choice(len(mix[0]),p=transfer(*mix)))
        self.turn=(self.turn+1)%4
        eligible=np.flatnonzero(~menu.certain)
        if len(eligible)==0:eligible=np.arange(len(menu.prior))
        distributions=[]
        for w in (self.order,self.mass):
            h=np.maximum(0., menu.features @ w["hidden.weight"].T+w["hidden.bias"])
            logits=menu.prior+h @ w["scores.weight"][self.option]+w["scores.bias"][self.option]
            distributions.append(distribution(logits[eligible]))
        return int(eligible[self.rng.choice(len(eligible),p=transfer(*distributions))])


def eval_arm(args):
    p,arm,opponent=args
    w={k:load(ROOT/p[k]) for k in ("old","new")}
    encoder=Player(ROOT/p["encoder"])
    returns=Returns(ROOT/p["returns"])
    out=ROOT/p["output"]
    with (out/(arm+"-"+opponent+".jsonl")).open("x") as stream:
        for pair in range(p["pairs"]):
            for white in (False,True):
                start=p["seed"]+8*pair+int(white)+4*int(opponent=="factored")
                def seat(side,encoder,rng,mode,**kw):
                    player=Seat(side,encoder,rng,mode,**kw)
                    if side==white:
                        order,mass=arm.split("_")
                        player.policy=MixedPlan(w[order],w[mass],rng)
                    return player
                seeds=[start,start+2]
                with patch.object(games,"Seat",seat):
                    row,_=games.make_game(encoder,returns,w["old"],w["old"],"plan" if opponent=="imitation" else "factored",
                                          white,seeds,[],False)
                if pair==0 and arm in ("new_new","old_old"):
                    ordinary,_=games.make_game(encoder,returns,w[arm.split("_")[0]],w["old"],
                                               "plan" if opponent=="imitation" else "factored",white,seeds,[],False)
                    assert row["moves"]==ordinary["moves"]
                stream.write(json.dumps(dict(pair=pair,white=white,seeds=seeds,**row))+"\n")


def main(path):
    p=read(path);out=ROOT/p["output"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    for name,dig in p["hashes"].items():assert sha(ROOT/name)==dig
    arms=["old_old","new_old","old_new","new_new"]
    tasks=[(p,arm,defender) for arm in arms for defender in p["defenders"]]
    with ProcessPoolExecutor(max_workers=4) as pool:list(pool.map(eval_arm,tasks))
    summary={}
    for defender in p["defenders"]:
        scores={}
        for arm in arms:
            rows,_=games.audited_scores(out/(arm+"-"+defender+".jsonl"))
            scores[arm]=np.asarray([(rows[i,True]+rows[i,False])/2 for i in range(p["pairs"])])
        estimate={}
        for label,diff in [("rankingAtOldConcentration",scores["new_old"]-scores["old_old"]),
                           ("concentrationAtOldRanking",scores["old_new"]-scores["old_old"]),
                           ("rankingAtNewConcentration",scores["new_new"]-scores["old_new"]),
                           ("fullGain",scores["new_new"]-scores["old_old"])]:
            rng=np.random.default_rng(p["seed"])
            boot=diff[rng.integers(len(diff),size=(10000,len(diff)))].mean(1)
            estimate[label]=dict(mean=float(diff.mean()),paired95=np.quantile(boot,[.025,.975]).tolist())
        summary[defender]=dict(points={k:float(2*v.sum()) for k,v in scores.items()},denominator=2*p["pairs"],contrasts=estimate)
    for name,dig in p["hashes"].items():assert sha(ROOT/name)==dig
    save(out/"review.json",summary)
    print(summary)


if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("--plan",type=Path,required=True)
    with compute_slot("separate changes in private plan rankings from confidence"):
        main(a.parse_args().plan)
