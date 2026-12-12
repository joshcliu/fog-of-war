"""Allocate a fifth-ply exchange evaluation to two privately nominated defender replies."""
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
from itertools import accumulate
import json
from math import tanh
from pathlib import Path
import statistics
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import torch
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import MODEL, RATES, root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import safe_menu
from benchmarks.strategic_options.refutation_study import Defender, OUT as WITNESS, summarize, supply
from benchmarks.strategic_options.reply_beam import Apprentice, DESIGN as BEAM, shortlist
from benchmarks.strategic_options.reply_forecasts import PLAN
from benchmarks.strategic_options.rook_line import material
from benchmarks.strategic_options.survey import model_paths
from benchmarks.strategic_options.verify import ending, reply_edges
from benchmarks.submission_composition.study import read, save, sha

DESIGN=Path(__file__).resolve().with_name("reply-beam-plans.json")
BEAM_RUN=ROOT/"results"/read(BEAM)["id"]
SLOTS=("control","learned")


def draw(points,mass,q):
    return points[min(len(points)-1,bisect_right(list(accumulate(mass)),q*sum(mass)))]


def exchange_increment(defender,b,hero):
    if ending(b,hero) is not None:
        return 0.
    gain=max(defender.witness(b).values())
    if gain<3: return 0.
    initial=material(b,hero)
    return .65*(tanh((initial+gain)/8)-tanh(initial/8))


def correct(move,policy,boards,weights,offsets,net,defender,odds,head):
    corrections=Counter()
    live,distinct,extended=0,0,0
    for i in range(8):
        # Reverse three bits so first-response strata are paired across both root actions.
        perm=((i&1)<<2)|(i&2)|((i&4)>>2)
        root=draw(boards,weights,(i+offsets[0])/8)
        b=root.copy(stack=False)
        hero=b.turn
        views=[observation(b,not hero)]
        b.push_uci(move)
        if ending(b,hero) is not None: continue
        views.append(observation(b,not hero))
        first=observation(b,hero)
        edges=sorted(reply_edges(b,odds,head),key=lambda e:e[0].uci())
        m=draw([x for x,_ in edges],[p for _,p in edges],(perm+offsets[1])/8)
        b.push(m)
        if ending(b,hero) is not None: continue
        views.append(observation(b,not hero))
        next_move,_=policy[first+"|"+observation(b,hero)]
        assert next_move in {a.uci() for a in fow_moves(b)}
        b.push_uci(next_move)
        if ending(b,hero) is not None: continue
        views.append(observation(b,not hero))
        menu=sorted(a.uci() for a in fow_moves(b))
        prior={x.uci():p for x,p in reply_edges(b,odds,head)}
        offers=shortlist(net,not hero,views,m.uci(),menu,prior)
        live+=1
        distinct+=offers["learned"]!=offers["control"]
        children={}
        for a in dict.fromkeys(offers["control"]+offers["learned"]):
            b.push_uci(a)
            children[a]=exchange_increment(defender,b,hero)
            b.pop()
            extended+=1
        for arm in SLOTS:
            corrections[arm]+=sum(prior[a]*children[a] for a in offers[arm])/8
    return dict(gain={arm:corrections[arm] for arm in SLOTS},draws=8,live=live,
                distinctShortlists=distinct,extendedChildren=extended)


def decide(case,net,defender,odds,head):
    item={"id":case["id"],"actions":case["actions"]}
    if "abstain" in case: return dict(item,abstain=case["abstain"])
    start=monotonic()
    prior=tracker(case["side"]=="white")
    for view in case["views"]: prior.observe(view)
    roots=case["row"]["roots"]
    weights=root_weights(prior,roots)
    solver=weighted_solver(defender.engine,weights)
    board_weights=sorted(((fen,w) for fen,w in zip(roots,weights,strict=True)
                          if ending(FowBoard(fen),case["side"]=="white") is None),key=lambda t:t[0])
    if not board_weights: return dict(item,abstain="no live boards")
    boards=[FowBoard(fen) for fen,_ in board_weights]
    mass=[w for _,w in board_weights]
    h=sha256("|".join(case["views"]).encode()).digest()
    offsets=[int.from_bytes(h[k:k+4],"big")/2**32 for k in (0,4)]
    original=[]
    extra=[]
    for action in case["actions"]:
        result,reason=solver.evaluate(roots,case["views"][-1],action,monotonic()+15)
        if result is None: return dict(item,abstain=reason)
        original.append(result["value"])
        extra.append(correct(action,result["byView"],boards,mass,offsets,net,defender,odds,head))
    allowed=case["actions"][1] in safe_menu(case["row"])
    shallow=original[1]-original[0]
    gaps={a:shallow+extra[1]["gain"][a]-extra[0]["gain"][a] for a in SLOTS}
    return dict(item,nominal=int(allowed and shallow>=.03),control=int(allowed and gaps["control"]>=.03),
                robust=int(allowed and gaps["learned"]>=.03),nominalValues=original,correctedGaps=gaps,
                dynamics=extra,elapsed=monotonic()-start)


def run():
    plan=read(DESIGN)
    beam=read(BEAM)
    assert read(BEAM_RUN/"review.json")["passed"]
    paths=[PLAN]+[ROOT/"benchmarks/plans"/(s+".json") for s in beam["transfer"]]
    protocols={p["id"]:p for p in map(read,paths)}
    panels,files=supply(protocols)
    confirmed={r["origin"] for r in read(BEAM_RUN/"forecasts.json")["transfer"]}
    panels["transfer"]=[r for r in panels["transfer"] if r["id"] in confirmed]
    assert {r["id"] for r in panels["transfer"]}==confirmed
    net_path=ROOT/beam["populationModel"]
    assert sha(net_path)==read(net_path.with_name("frozen.json"))["checkpoints"]["pooled"]
    out=ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    files.update([DESIGN,Path(__file__).resolve(),BEAM,BEAM_RUN/"forecasts.json",WITNESS/"refutation.so",
                  net_path,MODEL,RATES,*model_paths(),*paths])
    save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in sorted(files)})
    torch.set_num_threads(1)
    net=Apprentice()
    net.load_state_dict(torch.load(net_path,map_location="cpu",weights_only=True))
    net.eval()
    defender=Defender(WITNESS/"refutation.so")
    odds,head=map(read,model_paths())
    for name,rows in panels.items():
        choices=[decide(row,net,defender,odds,head["weights"]) for row in rows]
        save(out/(name+"-choices.json"),choices)
    for name in panels:
        path=out/(name+"-choices.json")
        decisions=read(path)
        learned=summarize(decisions,protocols)
        control=summarize([dict(r,robust=r.get("control",0)) for r in decisions],protocols)
        table={}
        for bot,scores in learned["points"].items():
            table[bot]={**scores,"learned":scores["robust"],"control":control["points"][bot]["robust"]}
            del table[bot]["robust"]
        passed=learned["passed"] and all(s["learned"]>s["control"] for s in table.values())
        a=[r for r in decisions if "dynamics" in r]
        report=dict(families=len(decisions),points=table,transferToFreshGames=bool(passed and name=="transfer"),
                    changedFromV5=learned["changed"],alternativeVsControl=sum(r["robust"]!=r["control"] for r in a),
                    alternativeVsShallow=sum(r["robust"]!=r["nominal"] for r in a),
                    abstentions=learned["abstentions"],paired=learned["paired"],
                    medianEngineeringSeconds=statistics.median(r["elapsed"] for r in a),choiceSha256=sha(path),
                    liveFourthPly=sum(b["live"] for r in a for b in r["dynamics"]),
                    changedReplySlots=sum(b["distinctShortlists"] for r in a for b in r["dynamics"]))
        save(out/(name+"-review.json"),report)
        print(name,json.dumps(report),flush=True)


if __name__=="__main__":
    with compute_slot("evaluate depth allocated by the private defender search proposer"):
        run()
