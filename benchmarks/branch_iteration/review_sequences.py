"""Value sealed private strategies directly by enumerating histories without sequence matrices."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read,save
from reference.evaluator import Stockfish
from research.observation_planner import best,compatible_boards, legal


def direct(boards,policy,ply,prior,engine,history=None):
    side=boards[0].turn
    groups={}
    fallback=Counter()
    value=0.
    def payoff(terminal):
        if terminal[0]=="1/2-1/2":return 0.
        return 1. if (terminal[0]=="1-0")==side else -1.
    follow={(a,u,v,tuple(menu)):p for (a,u,v,menu),p in policy["follow"]}
    for board in boards:
        before=observation(board,not side)
        for move,chance in policy["first"].items():
            b=board.copy(stack=False);b.push_uci(move)
            distribution=chance/len(boards)
            counts=history.copy() if history is not None else Counter({position_key(board):1})
            counts[position_key(b)]+=1
            end=outcome(b,counts)
            if end is not None:
                value+=distribution*payoff(end)
                continue
            our_seen=observation(b,side)
            their_seen=observation(b,not side)
            enemy_moves=legal(b)
            group=(before,their_seen,enemy_moves)
            if group not in groups:
                p=prior.probabilities(their_seen,enemy_moves,not side,ply+1)
                groups[group]=({k:v/sum(p.values()) for k,v in p.items()},defaultdict(float))
            _,joint=groups[group]
            for enemy in fow_moves(b):
                child=b.copy(stack=False);child.push(enemy)
                reps=counts.copy();reps[position_key(child)]+=1
                end=outcome(child,reps)
                if end is not None:
                    joint[enemy.uci()]+=distribution*payoff(end)
                    continue
                final_view=observation(child,side)
                legal_moves=sorted(fow_moves(child),key=lambda m:m.uci())
                menu=tuple(m.uci() for m in legal_moves)
                key=(move,our_seen,final_view,menu)
                if key in follow:
                    probs=follow[key];fallback["known"]+=1
                else:
                    probs={best(prior.probabilities(final_view,menu,side,ply+2)):1.}
                    fallback["unseenOrZeroReach"]+=1
                assert set(probs)<=set(menu) and abs(sum(probs.values())-1.)<1e-7
                children=[]
                for m in legal_moves:
                    after=child.copy(stack=False);after.push(m);children.append(after)
                vals=engine.children(child,legal_moves,children)
                for m,after,score in zip(menu,children,vals,strict=True):
                    if m not in probs:continue
                    counter=reps.copy();counter[position_key(after)]+=1
                    end=outcome(after,counter)
                    gain=payoff(end) if end else score*(1. if side else -1.)
                    joint[enemy.uci()]+=distribution*probs[m]*gain
    worst=forecast=value
    for probabilities,weighted in groups.values():
        assert set(probabilities)==set(weighted)
        worst+=min(weighted.values())
        forecast+=sum(probabilities[k]*v for k,v in weighted.items())
    return dict(worst=worst,forecast=forecast),dict(fallback)


def replay(row,plan):
    s=row["case"];folder=ROOT/s["directory"];side=s["white"];ply=s["ply"]
    frames=read(folder/"replay.json")["frames"]
    actual=FowBoard()
    counts=Counter({position_key(actual):1})
    for e in frames[1:ply+1]:
        actual.push_uci(e["move"]);counts[position_key(actual)]+=1
    logs=[json.loads(v) for v in (folder/"opponent.jsonl").read_text().splitlines()]
    log,=[l for l in logs if l["ply"]==ply]
    boards,_=compatible_boards(log["roots"],observation(actual,side),side,legal(actual))
    random.Random(s["sample"]).shuffle(boards)
    held=boards[plan["roots"]:plan["roots"]+plan["validationRoots"]]
    policies=read(ROOT/plan["output"]/s["id"]/"policies.json")
    engine=Stockfish(ROOT/plan["engine"])
    original=engine.engine.analyse
    def cold(board,*args,**kwargs):return original(board,*args,game=object(),**kwargs)
    engine.engine.analyse=cold
    prior=RolloutOpponent(ROOT/plan["model"])
    maximum=0.; fallback={}
    try:
        for label,roots,history in (("heldout",held,None),("actual",[actual],counts)):
            fallback[label]={}
            for arm,policy in policies.items():
                scores,fallback[label][arm]=direct(roots,policy,ply,prior,engine,history)
                maximum=max(maximum,max(abs(v-row[label][arm][k]) for k,v in scores.items()))
        assert maximum<1e-7, (s["id"],maximum)
        return dict(case=s["id"],maximumError=maximum,fallback=fallback)
    finally:
        engine.close()


if __name__=="__main__":
    p=read(sys.argv[1]);folder=ROOT/p["output"]
    with compute_slot("independent two-sided private strategy replay"):
        rows=[r for r in read(folder/"cases.json") if r["status"]=="complete"]
        with ProcessPoolExecutor(max_workers=p["workers"]) as pool:
            checks=list(pool.map(partial(replay,plan=p),rows))
        result=dict(positions=len(checks),modelValuesChecked=len(checks)*12,
                    maximumError=max(r["maximumError"] for r in checks),cases=checks)
        save(folder/"independent-review.json",result)
        print(json.dumps({k:v for k,v in result.items() if k!="cases"}))
