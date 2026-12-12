"""Measure how often changing the private error model actually changes a move on identical saved trees."""
from collections import Counter
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard, fow_moves, observation
import chess


def move(key):
    return chess.Move(key & 63,(key>>6)&63,(key>>12) or None)


def run(engine_cls, source, visible):
    graph=read(source/"tree.json")
    positions=read(source/"result.json")["fixed"]["roots"]
    state=random.Random(379833022).getstate()[1]
    engine=engine_cls(list(state[:-1]),state[-1])
    side=graph["perspective"]
    nodes=[graph["nodes"][str(i)] for i in range(len(graph["nodes"]))]
    for i,n in enumerate(nodes):
        assert engine.add_node(n["owner"],not n["keys"],0.,n["whiteValue"] or 0.,n["info"])==i
    seeded=set()
    for i,n in enumerate(nodes):
        if not n["keys"]: continue
        engine.link_children(i,n["keys"],n["children"])
        if n["info"] not in seeded:
            for k,p in zip(n["keys"],n["probabilities"]): engine.seed_regret(n["info"],k,p)
            seeded.add(n["info"])
    counts=Counter()
    example=None
    seen=set()
    def attach(index, board):
        nonlocal example
        assert index not in seen
        seen.add(index)
        n=nodes[index]
        if not n["keys"]:return
        assert board.turn==n["owner"]
        legal=set(fow_moves(board))
        moves=[move(k) for k in n["keys"]]
        assert set(moves)==legal,(source,index,board.fen())
        if n["owner"]!=side:
            view=observation(board,board.turn)
            mask=sum(1<<i for i,x in enumerate(view) if x!="?")
            masks=[sum(1<<i for i,x in enumerate(view) if x==symbol) for symbol in "PNBRQKpnbrqk"]
            engine.set_private_reply(index,mask,masks)
            p=engine.private_reply_at(index)
            counts["opponentMenus"]+=1
            if 0. in p:
                counts["filtered"]+=1
                counts["removed"]+=p.count(0.)
                if example is None:
                    example=dict(node=index,actorWhite=board.turn,privateView=view,
                                 excluded=[m.uci() for m,q in zip(moves,p) if not q])
        for m,child in zip(moves,n["children"]):
            board.push(m)
            attach(child,board)
            board.pop()
    roots=graph["roots"]
    if visible:
        for index,fen in zip(roots,positions,strict=True): attach(index,FowBoard(fen))
        assert len(seen)==len(nodes)
    weights=graph["weights"]
    choices=sorted(nodes[roots[0]]["keys"])
    info=nodes[roots[0]]["info"]
    assert all(nodes[i]["info"]==info and sorted(nodes[i]["keys"])==choices for i in roots)
    snapshots={}
    for passes in range(129):
        if passes in (0,128):
            policy=engine.current_strategy(info,choices)
            vals=[dict(x) for x in engine.root_child_values(roots,side)]
            average={k:sum(w*v[k] for w,v in zip(weights,vals))/sum(weights) for k in choices}
            snapshots[str(passes)]=dict(probabilities=dict(zip(choices,policy)),actionValues=average,
                policyMove=move(choices[max(range(len(choices)),key=policy.__getitem__)]).uci(),
                valueMove=move(max(choices,key=average.__getitem__)).uci())
        if passes<128: engine.equilibrium_pass_reach_weighted(roots,side,weights)
    return dict(snapshots=snapshots,counts=dict(counts),example=example)


def main(plan_name):
    design=read(plan_name)
    native=ROOT/design["native"]
    sys.path.insert(0,str(native))
    import fow_rust
    for n,h in design["pins"].items():assert sha(ROOT/n)==h,n
    arms={}
    for arm in ("plain","visible"):
        if arm=="plain": fow_rust.EqEngine.enable_opponent_slip()
        else: fow_rust.EqEngine.enable_visible_slip()
        arms[arm]={n:run(fow_rust.EqEngine,ROOT/n,arm=="visible") for n in design["positions"]}
    assert not fow_rust.EqEngine.visible_counts()[2]
    rows={}
    for n in design["positions"]:
        a,b=arms["plain"][n],arms["visible"][n]
        stages={}
        for label in ("0","128"):
            x,y=a["snapshots"][label],b["snapshots"][label]
            tv=.5*sum(abs(p-y["probabilities"][k]) for k,p in x["probabilities"].items())
            if label=="0": assert tv==0.
            stages[label]=dict(plain=x["policyMove"],visible=y["policyMove"],policyTV=tv,
                maxActionValueShift=max(abs(p-y["actionValues"][k]) for k,p in x["actionValues"].items()),
                plainValueMove=x["valueMove"],visibleValueMove=y["valueMove"])
        rows[n]=dict(stages=stages,counts=b["counts"],example=b["example"])
    nchanged=sum(v["stages"]["128"]["plain"]!=v["stages"]["128"]["visible"] for v in rows.values())
    mass_changes=sorted(v["stages"]["128"]["policyTV"] for v in rows.values())
    counts=sum((Counter(v["counts"]) for v in rows.values()),Counter())
    result=dict(rows=rows,changed=nchanged,total=len(rows),counts=counts,
                medianRedistributedProbability=(mass_changes[6]+mass_changes[7])/2,
                design=sha(plan_name),scope="Fixed-tree diagnostic on 14 historical positions. Frozen nodes, leaf values, initial policies, chance weights, and solve iterations. No new games.")
    out=ROOT/design["output"]
    out.mkdir(exist_ok=False)
    save(out/"result.json",result)
    print({k:v for k,v in result.items() if k!="rows"})


if __name__=="__main__":
    with compute_slot("fixed-tree causal comparison of visible opponent defense"):
        main(Path(sys.argv[1]))
