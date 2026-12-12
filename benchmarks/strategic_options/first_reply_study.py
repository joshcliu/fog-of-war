"""Qualify early private reply search and score sealed decisions on existing terminal pairs."""
from collections import Counter, defaultdict
from itertools import islice
from math import log, tanh
from pathlib import Path
from statistics import mean, median
from time import monotonic
from unittest.mock import patch
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.first_reply import FirstReply, Group
from benchmarks.strategic_options.history_plans import MODEL, RATES, root_weights, tracker, weighted_solver
from benchmarks.strategic_options.refutation_study import PLAN, supply, summarize
from benchmarks.strategic_options.reply_beam import DESIGN as BEAM
from benchmarks.strategic_options.reserve_panel import HERE, LIBRARY
from benchmarks.strategic_options.survey import model_paths
from benchmarks.strategic_options.verify import ending, reply_edges
from benchmarks.submission_composition.study import read, save, sha

DESIGN = HERE/"first-reply-reversals.json"
OUT = ROOT/"results"/read(DESIGN)["id"]
WEIGHTS = ROOT/read(BEAM)["populationModel"]
LIB = OUT/"first-reply.so"


def static(board, hero):
    end = ending(board,hero)
    if end is not None:
        return end
    material = sum(w*(len(board.pieces(t,hero))-len(board.pieces(t,not hero)))
                   for t,w in enumerate([0,1,3,3,5,9]) if t)
    return .65*tanh(material/8)


def mechanics(model):
    odds, head = map(read,model_paths())
    head = head["weights"]
    positions = [(FowBoard().fen(),"e2e4"),("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1","e1g1"),
                 ("7k/P7/8/8/8/8/8/K7 w - - 0 1","a7a8n"),("7k/8/8/8/8/8/8/K7 w - - 99 50","a1b1")]
    edges = 0
    for fen,move in positions:
        b = FowBoard(fen)
        hero = b.turn
        result = model.expand(fen,observation(b,hero),move)
        before = observation(b,not hero)
        b.push_uci(move)
        if ending(b,hero) is not None:
            assert result == ending(b,hero)
            continue
        first, views, rows = result
        assert first.decode()==observation(b,hero) and tuple(v.decode() for v in views)==(before,observation(b,not hero))
        prior = {m.uci():v for m,v in reply_edges(b,odds,head)}
        assert {r.move.decode() for r in rows}=={m.uci() for m in fow_moves(b)}
        for r in rows:
            uci=r.move.decode()
            assert abs(r.prior-prior.get(uci,0.))<1e-10
            b.push_uci(uci)
            assert bool(r.terminal)==(ending(b,hero) is not None) and abs(static(b,hero)-r.value)<1e-10
            if not r.terminal:
                actual=FowBoard(r.fen.decode())
                assert (actual.board_fen(promoted=True),actual.turn,actual.ep_square,actual.castling_rights,actual.halfmove_clock)==(
                    b.board_fen(promoted=True),b.turn,b.ep_square,b.castling_rights,b.halfmove_clock)
                assert r.view.decode()==observation(b,hero)
            b.pop()
            edges+=1
    twins=[FowBoard(f) for f in ("7k/8/8/8/8/8/P7/K7 w - - 0 1","6k1/8/8/8/8/8/P7/K7 w - - 0 1")]
    group=Group()
    expected=Counter()
    for b,w in zip(twins,(.3,.7)):
        group.paths[b.fen()]=w
        for move in fow_moves(b):
            b.push(move)
            v=ending(b,True)
            if v is None:
                v=0.
                for reply,prob in reply_edges(b,odds,head):
                    b.push(reply)
                    v+=prob*static(b,True)
                    b.pop()
            expected[move.uci()]+=w*v
            b.pop()
    view=observation(twins[0],True)
    assert view==observation(twins[1],True)
    v=model.deepen(group,view.encode(),monotonic()+10)
    reverse=Group(paths=Counter(dict(reversed(list(group.paths.items())))))
    assert abs(v-max(expected.values()))<1e-10 and abs(v-model.deepen(reverse,view.encode(),monotonic()+10))<1e-10
    # These roots differ only in the hidden white king. Black must see the same reply distribution.
    outputs=[]
    for fen in ("7k/7p/8/8/8/8/P7/K7 w - - 0 1","7k/7p/8/8/8/8/P7/1K6 w - - 0 1"):
        board=FowBoard(fen)
        _,views,rows=model.expand(fen,observation(board,True),"a2a3")
        q=model.response(False,views,rows,{})
        outputs.append((views,{r.move.decode():float(p) for r,p in zip(rows,q)}))
    assert outputs[0]==outputs[1]
    return dict(twoPlyRefereeEdges=edges,terminalAfterOwn=True,commonMoveDoubleRootValue=v,
                matchesReversedRootOrder=True,identicalDefenderForecastOnHiddenTwins=True)


def panels():
    paths=[PLAN,*(ROOT/"benchmarks/plans"/(name+".json") for name in read(BEAM)["transfer"])]
    plans={p["id"]:p for p in map(read,paths)}
    cases,inputs=supply(plans)
    previous=ROOT/"results/local-private-reply-beam-2026-11-17-v1/forecasts.json"
    eligible={r["origin"] for r in read(previous)["transfer"]}
    cases["transfer"]=[c for c in cases["transfer"] if c["id"] in eligible]
    assert len(cases["development"])==16 and len(cases["transfer"])==len(eligible)==24
    return plans,cases,inputs|set(paths)|{previous}


def original_parity(model,c):
    row=c["row"]
    inst=tracker(c["side"]=="white")
    for v in c["views"]:inst.observe(v)
    solver=weighted_solver(model.engine,root_weights(inst,row["roots"]))
    with patch.object(model,"response",lambda white,views,rows,cache:np.array([r.prior for r in rows])):
        ref=model.decide(row,c["views"],c["actions"],monotonic()+90,compare=True)
    for a,x in zip(c["actions"],ref["values"]["oracle"],strict=True):
        y,why=solver.evaluate(row["roots"],c["views"][-1],a,monotonic()+60)
        assert why=="complete" and abs(x-y["value"])<1e-8,(a,x,y,why)
    return c["id"]


def join(rows,plans):
    scores={}
    totals=defaultdict(lambda:defaultdict(list))
    lookup={r["id"]:r for r in rows if r.get("reason")=="complete"}
    observed=0
    for name,plan in plans.items():
        for j in plan["jobs"]:
            r=lookup.get(name+"/"+str(j["parent"]))
            if not r:continue
            path=ROOT/plan["output"]/f"branch-{j['index']:04d}"/"moves.jsonl"
            with path.open() as f: moves=[json.loads(line)["move"] for line in islice(f,2)]
            assert moves[0]==r["actions"][j["action"]]
            actual=moves[1] if len(moves)>1 else "terminal"
            observed+=1
            for kind,dist in r["forecasts"][j["action"]].items():
                prob=dist.get(actual,0.)
                top=min(dist,key=lambda m:(-dist[m],m))
                totals[j["opponent"]][kind].append((-log(max(1e-6,prob)),int(top==actual),int(prob>0)))
    for kind in ("target","oracle"):
        rec=[dict(id=r["id"],robust=r.get("choices",{}).get(kind,0),nominal=r.get("choices",{}).get("mass",0),
             **({} if r.get("reason")=="complete" else {"abstain":r["reason"]})) for r in rows]
        s=summarize(rec,plans)
        scores[kind]={k:v for k,v in s.items() if k not in ("passed","origins")}
    a=list(lookup.values())
    return dict(strengthOnArchivedPairs=scores,scoredFirstReplies=observed,
                firstReply={op:{k:dict(n=len(v),meanLogLoss=mean(t[0] for t in v),top=sum(t[1] for t in v),
                supported=sum(t[2] for t in v)) for k,v in arms.items()} for op,arms in totals.items()},
                targetDiffersFromMass=sum(r["choices"]["target"]!=r["choices"]["mass"] for r in a),
                targetDiffersFromOracle=sum(r["choices"]["target"]!=r["choices"]["oracle"] for r in a),
                medianUnboundedSeconds=median(r["seconds"] for r in a) if a else None)


def main():
    torch.set_num_threads(1)
    assert sha(WEIGHTS)==read(WEIGHTS.with_name("frozen.json"))["checkpoints"]["pooled"]
    OUT.mkdir(exist_ok=True)
    assert not (OUT/"development-choices.json").exists(), "Choices already sealed"
    save(OUT/"protocol.json",read(DESIGN))
    source=LIBRARY.with_suffix(".cpp")
    built=LIB.with_suffix(".cpp")
    built.write_text(source.read_text()+'\n#include "first_reply.hpp"\n')
    subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC","-I",HERE,built,"-o",LIB],check=True)
    model=FirstReply(LIB,WEIGHTS)
    save(OUT/"mechanics.json",mechanics(model))
    plans,cases,inputs=panels()
    parity=[]
    for group in ("development","transfer"):
        rows=[]
        for c in cases[group]:
            r={"reason":c["abstain"]} if "abstain" in c else model.decide(c["row"],c["views"],c["actions"],monotonic()+90,compare=True)
            if group=="development" and r["reason"]=="complete" and len(parity)<2:parity.append(original_parity(model,c))
            rows.append(dict(id=c["id"],actions=c["actions"],**r))
        save(OUT/(group+"-choices.json"),rows)
    assert len(parity)==2
    for group in cases:
        sealed=OUT/(group+"-choices.json")
        save(OUT/(group+"-review.json"),dict(join(read(sealed),plans),choiceHash=sha(sealed)))
    pin_study(inputs,parity)


def pin_study(inputs,parity):
    files=inputs|{DESIGN,Path(__file__).resolve(),HERE/"first_reply.py",HERE/"first_reply.hpp",LIBRARY.with_suffix(".cpp"),LIB,MODEL,RATES,WEIGHTS,*model_paths()}
    save(OUT/"pins.json",dict(originalSolverParity=parity,hashes={str(p.relative_to(ROOT)):sha(p) for p in sorted(files)}))


if __name__=="__main__":
    with compute_slot("qualify first-reply reversal search and seal archived choices"):
        main()

