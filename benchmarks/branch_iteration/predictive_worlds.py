"""Score small private board sets by how accurately they predict future observations."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import random
import sys
from time import perf_counter
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard,fow_moves,observation,outcome,position_key
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.observation_planner import compatible_boards
from research.predictive_worlds import representatives,signature


def distribution(reps,source,column):
    probs=Counter()
    for i,weight in reps:
        probs[source[i][column]]+=weight
    assert abs(probs.total()-1.)<1e-8
    return probs


def brier(probs,target):
    return 1.+sum(p*p for p in probs.values())-2.*probs[target]


def can_follow(board,move,side,t1,t2):
    after=board.copy(stack=False);after.push_uci(move)
    reps=Counter([position_key(board),position_key(after)])
    if outcome(after,reps) or observation(after,side)!=t1:
        return False
    for action in fow_moves(after):
        child=after.copy(stack=False);child.push(action)
        if observation(child,side)==t2:
            counts=reps.copy();counts[position_key(child)]+=1
            if outcome(child,counts) is None:return True
    return False


def case(s,p):
    d=ROOT/s["directory"]
    out=ROOT/p["output"]/s["id"]
    out.mkdir()
    game=read(d/"replay.json")
    side,ply=s["white"],s["ply"]
    name="white" if side else "black"
    assert game[name]=="release" and not game.get("failedSide")
    frames=game["frames"]
    if ply+3>=len(frames):
        return dict(s=s,status="no-next-decision")
    tracker=ObservationTracker(side)
    for i in range(ply+1):
        tracker.observe(frames[i][name])
        if i<ply and i%2==int(not side):
            tracker.record_move(chess.Move.from_uci(frames[i+1]["move"]))
    menu=tuple(sorted(m.uci() for m in tracker.legal_moves()))
    logs=[json.loads(v) for v in (d/"opponent.jsonl").read_text().splitlines()]
    log,=[r for r in logs if r["ply"]==ply]
    if log["source"]!="search" or log.get("error") or not log.get("roots"):
        return dict(s=s,status="no-search")
    roots,_=compatible_boards(log["roots"],tracker.current,side,menu)
    if len(roots)<8:return dict(s=s,status="insufficient-roots",distinct=len(roots))
    random.Random(s["shuffle"]).shuffle(roots)
    cut=len(roots)-max(2,len(roots)//4)
    start=perf_counter()
    source=[signature(b,menu) for b in roots[:cut]]
    selected=representatives(source,4)
    elapsed=perf_counter()-start
    arms=dict(uniform=[(i,.25) for i in range(4)], compressed=selected, all=[(i,1./cut) for i in range(cut)])
    save(out/"private.json",dict(source=[b.fen(en_passant="fen") for b in roots[:cut]],
                                  selected=arms,menu=menu))
    held=[signature(b,menu) for b in roots[cut:]]
    actual_move=frames[ply+1]["move"]
    assert actual_move==log["move"]
    pos=menu.index(actual_move);view1,view2=frames[ply+1][name],frames[ply+2][name]
    work=[can_follow(b,actual_move,side,view1,view2) for b in roots[:cut]]
    metrics={}
    for arm,reps in arms.items():
        laws=[distribution(reps,source,j) for j in range(len(menu))]
        losses=[brier(laws[j],v) for h in held for j,v in enumerate(h)]
        metrics[arm]=dict(heldoutBrier=float(np.mean(losses)),actualBrier=brier(laws[pos],("observe",view1)),
                          twoViewSupported=any(work[i] for i,w in reps if w>0))
    return dict(s=s,status="complete",distinct=len(roots),source=cut,heldout=len(held),selectionSeconds=elapsed,
                metrics=metrics)


def summary(rows):
    tested=[r for r in rows if r["status"]=="complete"]
    panels=Counter(r["s"]["panel"] for r in tested)
    metrics={}
    for arm in ("uniform","compressed","all"):
        metrics[arm]={k:float(np.mean([r["metrics"][arm][k] for r in tested])) for k in ("heldoutBrier","actualBrier")} if tested else {}
        metrics[arm]["twoViewSupported"]=sum(r["metrics"][arm]["twoViewSupported"] for r in tested)
    if not tested:
        return dict(counts=dict(Counter(r["status"] for r in rows)),eligible=0,passes=False)
    family=defaultdict(list);per_panel=defaultdict(list)
    for r in tested:
        diff=r["metrics"]["compressed"]["heldoutBrier"]-r["metrics"]["uniform"]["heldoutBrier"]
        family[r["s"]["seed"]].append(diff)
        per_panel[r["s"]["panel"]].append(diff)
    v=list(family.values());sums=np.array([sum(a) for a in v]);counts=np.array([len(a) for a in v])
    i=np.random.default_rng(134120099).integers(0,len(v),size=(10000,len(v)))
    interval=np.quantile(sums[i].sum(1)/counts[i].sum(1),[.025,.975]).tolist()
    by_panel={k:float(np.mean(x)) for k,x in per_panel.items()}
    passed=(len(tested)>=12 and min(panels[k] for k in ("risk","escape"))>=4 and interval[1]<0 and max(by_panel.values())<=0
            and metrics["compressed"]["actualBrier"]<=metrics["uniform"]["actualBrier"]
            and metrics["compressed"]["twoViewSupported"]>=metrics["uniform"]["twoViewSupported"])
    return dict(counts=dict(Counter(r["status"] for r in rows)),eligible=len(tested),metrics=metrics,panels=dict(panels),
                heldoutDifferenceByPanel=by_panel,paired95=interval,passes=bool(passed),
                medianSelectionSeconds=float(np.median([r["selectionSeconds"] for r in tested])))


def main():
    p=read(sys.argv[1])
    out=ROOT/p["output"]
    with compute_slot(p["id"]):
        out.mkdir(exist_ok=False)
        for f,h in p["hashes"].items():assert sha(ROOT/f)==h,f
        save(out/"protocol.json",p)
        save(out/"implementation.json",{str(f.relative_to(ROOT)):sha(f) for f in (Path(__file__).resolve(),ROOT/"research/predictive_worlds.py")})
        test=[("same","a")]*3+[("other","b")]
        test_reps=representatives(test,2)
        assert test_reps==[(0,.75),(3,.25)] and brier(Counter({"a":1.}),"a")==0.
        with ProcessPoolExecutor(max_workers=4) as pool:
            rows=list(pool.map(partial(case,p=p),p["cases"]))
        save(out/"cases.json",rows)
        res=summary(rows);save(out/"result.json",res)
        print(json.dumps(res))


if __name__=="__main__":
    main()
