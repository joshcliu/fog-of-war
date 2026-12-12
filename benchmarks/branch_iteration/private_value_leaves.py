"""Construct counterfactual private observations for evaluating a learned continuation value."""
from collections import Counter
from pathlib import Path
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import observation,position_key
from benchmarks.branch_iteration.private_set_study import private_input, trace
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read,save,sha
from research.observation_planner import compatible_boards, legal, sample, terminal
from research.private_set_ranker import PrivateState


def construct(p):
    pc=read(ROOT/p["archivePlan"])
    specs={s["id"]:s for s in read(ROOT/p["archiveSources"])["cases"]}
    opponent=RolloutOpponent(ROOT/p["publicReply"])
    result={}
    for case in pc["cases"].values():
        spec=specs[case["id"]]
        data=read(ROOT/pc["discovery"]/case["id"]/(case["side"]+"-private.json"))
        private={k:data[k] for k in ("side","observations","ownMoves")}
        state=PrivateState.restore(private)
        row=trace(ROOT/spec["directory"]/"opponent.jsonl",case["ply"])
        boards,_=compatible_boards(row["roots"],state.view,state.side,state.menu)
        assert len(boards)>=8
        rng=random.Random(p["replySeed"]+case["index"])
        quantiles=[rng.random() for _ in boards]
        leaves={}
        for a in case["actions"]:
            paths=[]
            for b,q in zip(boards,quantiles,strict=True):
                reps=Counter({position_key(b):1})
                after=b.copy(stack=False)
                after.push_uci(a)
                reps[position_key(after)]+=1
                first=observation(after,state.side)
                v=terminal(after,state.side,reps)
                if v is None:
                    view=observation(after,not state.side)
                    menu=legal(after)
                    reply=sample(opponent.probabilities(view,menu,not state.side,case["ply"]+1),q)
                    after.push_uci(reply)
                    reps[position_key(after)]+=1
                    v=terminal(after,state.side,reps)
                if v is None:
                    paths.append(dict(views=[first,observation(after,state.side)]))
                else:
                    paths.append(dict(exact=(v+1.)/2.))
            leaves[a]=paths
        result[case["id"]]=dict(private=private,actions=leaves,native=case["policy"]["native"],seed=case["originSeed"])
    return result


if __name__=="__main__":
    path=Path(sys.argv[1])
    plan=read(path)
    with compute_slot("seal two-ply private evaluation leaves"):
        out=ROOT/plan["localInputs"]
        out.mkdir(exist_ok=False)
        for name,digest in plan["localHashes"].items():
            assert sha(ROOT/name)==digest,name
        result=construct(plan)
        save(out/"private-leaves.json",result)
        print(len(result),sum(len(v) for r in result.values() for v in r["actions"].values()))
