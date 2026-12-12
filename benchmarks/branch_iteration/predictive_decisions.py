"""Test predictive compression by actually choosing root moves on different game families."""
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
from referee import FowBoard,position_key
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read,save,sha
from reference.evaluator import Stockfish
from research.observation_planner import Simulator,Reply,compatible_boards,evaluate,fit
from research.predictive_worlds import representatives,signature
from research.weighted_private_plan import fit_weighted


def weigh_fixture():
    common=("shared","even after reply")
    def item(a,b):return {"take":Reply(None,common,{"left":a,"right":b},"left"),"settle":Reply(.4,(),{},None)}
    rows=[item(1.,-1.),item(-1.,1.)]
    assert fit_weighted(rows,[.5,.5])==fit(rows)
    weighted=fit_weighted(rows,[.75,.25])
    assert weighted==fit([rows[0],rows[0],rows[0],rows[1]]) and weighted[0]=="take"
    assert fit_weighted(rows,[0.,1.])==fit([rows[1]])


def test_case(s,p):
    folder=ROOT/s["directory"];out=ROOT/p["output"]/s["id"];out.mkdir()
    game=read(folder/"replay.json");frames=game["frames"]
    side,ply=s["white"],s["ply"];color="white" if side else "black"
    assert game[color]=="release" and not game.get("failedSide")
    if len(frames)<=ply+3:return dict(s=s,status="no-next-decision")
    tracker=ObservationTracker(side)
    for i in range(ply+1):
        tracker.observe(frames[i][color])
        if i<ply and i%2==int(not side):tracker.record_move(chess.Move.from_uci(frames[i+1]["move"]))
    menu=tuple(sorted(m.uci() for m in tracker.legal_moves()))
    logs=[json.loads(x) for x in (folder/"opponent.jsonl").read_text().splitlines()]
    row,=[r for r in logs if r["ply"]==ply]
    if row["source"]!="search" or row.get("error") or not row.get("roots"):return dict(s=s,status="no-search")
    roots,_=compatible_boards(row["roots"],tracker.current,side,menu)
    if len(roots)<8:return dict(s=s,status="insufficient-roots",distinct=len(roots))
    random.Random(s["shuffle"]).shuffle(roots)
    limit=len(roots)-max(2,len(roots)//4)
    t0=perf_counter()
    selected=representatives([signature(b,menu) for b in roots[:limit]],4)
    cost=perf_counter()-t0
    ids=[i for i,_ in selected]
    weights=[w for _,w in selected]
    rng=random.Random(s["responses"])
    qs=[rng.random() for _ in roots[:limit]]
    engine=Stockfish(ROOT/p["engine"])
    original=engine.engine.analyse
    def cold(board,*a,**kw):return original(board,*a,game=object(),**kw)
    engine.engine.analyse=cold
    try:
        sim=Simulator(RolloutOpponent(ROOT/p["model"]),engine,ply)
        samples={i:{a:sim.observe_reply(roots[i],a,qs[i]) for a in menu} for i in sorted(set(range(4))|set(ids))}
        uniform,choice_u,_=fit([samples[i] for i in range(4)])
        chosen=[samples[i] for i in ids]
        equal,choice_e,_=fit(chosen)
        weighted,choice_w,_=fit_weighted(chosen,weights)
        native=row["move"]
        plans=dict(uniform=(uniform,choice_u[uniform]),equal=(equal,choice_e[equal]),
                   weighted=(weighted,choice_w[weighted]),native=(native,choice_w[native]))
        actions={k:t[0] for k,t in plans.items()}
        save(out/"policy.json",dict(actions=actions,rootMenu=menu,selected=selected,
             uniformRoots=[b.fen(en_passant="fen") for b in roots[:4]],
             selectedRoots=[roots[i].fen(en_passant="fen") for i in ids],
             follow={k:[[list(view),a] for view,a in sorted(mapping.items())] for k,(_,mapping) in plans.items()}))
        def score(positions):
            entries={a:[sim.observe_reply(b,a,q,h) for b,q,h in positions] for a in sorted(set(actions.values()))}
            return {k:evaluate(a,mapping,entries[a]) for k,(a,mapping) in plans.items()}
        held=score([(b,rng.random(),None) for b in roots[limit:limit+8] for _ in range(2)])
        board=FowBoard();counts=Counter({position_key(board):1})
        for f in frames[1:ply+1]:
            board.push_uci(f["move"]);counts[position_key(board)]+=1
        assert frames[ply+1]["move"]==native
        observed=score([(board,rng.random(),counts) for _ in range(8)])
        danger={}
        for k,a in actions.items():
            after=board.copy(stack=False);after.push_uci(a)
            danger[k]=after.is_attacked_by(not side,after.king(side))
        return dict(s=s,status="complete",actions=actions,heldout=held,actual=observed,unsafe=danger,
                    distinct=len(roots),heldoutCount=min(len(roots)-limit,8),compressionSeconds=cost)
    finally:engine.close()


def review(rows):
    done=[r for r in rows if r["status"]=="complete"]
    result=dict(counts=dict(Counter(r["status"] for r in rows)),eligible=len(done),passes=False)
    if not done:return result
    arms=("uniform","equal","weighted","native")
    means={phase:{arm:float(np.mean([r[phase][arm]["value"] for r in done])) for arm in arms} for phase in ("heldout","actual")}
    groups=defaultdict(list);panels=defaultdict(list)
    for r in done:
        d=r["heldout"]["weighted"]["value"]-r["heldout"]["uniform"]["value"]
        groups[r["s"]["seed"]].append(d);panels[r["s"]["panel"]].append(d)
    v=list(groups.values());sums=np.array([sum(x) for x in v]);ns=np.array([len(x) for x in v])
    i=np.random.default_rng(134136199).integers(0,len(v),size=(10000,len(v)))
    bounds=np.quantile(sums[i].sum(1)/ns[i].sum(1),[.025,.975]).tolist()
    danger={a:sum(r["unsafe"][a] for r in done) for a in arms}
    diff={k:float(np.mean(v)) for k,v in panels.items()}
    result.update(means=means,heldoutPanelDeltas=diff,paired95=bounds,unsafe=danger,
                  changesAgainstUniform=sum(r["actions"]["uniform"]!=r["actions"]["weighted"] for r in done),
                  changesFromWeights=sum(r["actions"]["equal"]!=r["actions"]["weighted"] for r in done))
    result["passes"]=bool(len(done)>=12 and min(len(panels[p]) for p in ("king-escape","private-opening"))>=4
                          and min(diff.values())>0 and bounds[0]>0 and means["actual"]["weighted"]>=max(means["actual"][a] for a in ("native","uniform"))
                          and danger["weighted"]<=danger["native"])
    return result


if __name__=="__main__":
    plan=read(sys.argv[1]);output=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        output.mkdir(exist_ok=False)
        for f,h in plan["hashes"].items():assert sha(ROOT/f)==h,f
        save(output/"protocol.json",plan)
        save(output/"implementation.json",{str(f.relative_to(ROOT)):sha(f) for f in (Path(__file__).resolve(),ROOT/"research/weighted_private_plan.py")})
        weigh_fixture()
        with ProcessPoolExecutor(max_workers=4) as pool:
            rows=list(pool.map(partial(test_case,p=plan),plan["cases"]))
        save(output/"cases.json",rows)
        result=review(rows);save(output/"result.json",result);print(json.dumps(result))
