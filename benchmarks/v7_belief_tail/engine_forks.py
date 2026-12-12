"""At identical v7 snapshots, qualify the fixed-work decision and play out the clock."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import copy
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.v7_belief_tail import engine_study as engine
from benchmarks.v7_exchange_forks.study import restore
from benchmarks.greek_gift_model import expert_choice_study as fork
from benchmarks.compute_slot import compute_slot

PLAN=HERE/"fork-protocol.json"
read,save=fork.read,engine.save
live=fork.live
KEYS=("choice","move","strategy","beliefRootSignature","positions","rootWorlds","carriedWorlds","iterations","expansions","decisionSource")


def build(plan,out):
    src=out/"sources"
    shutil.copytree(ROOT/plan["laboratory"]/"sources",src)
    belief=src/"belief.cpp"
    mech=read(engine.PLAN)
    if engine.digest(belief)!=mech["frozenSha"]:raise ValueError("Lab and frozen belief differ")
    source=engine.make_source(mech)
    signature="int fb_observe(void* p,const char* view,double seconds) {"
    source=engine.replace_once(source,signature,signature+"\n    if(useCombined) return engineObserve<true,true>(p,view,seconds);")
    belief.write_text("static bool useCombined=false;\n"+source)
    brain=src/"brain.cpp"
    body=engine.replace_once(brain.read_text(),'            if(line=="LABACTUAL"){','''
            if(line=="LATCHBELIEF" && bot) {
                useCombined=true;
                std::cout<<R"({"enabled":true})"<<std::endl;
                continue;
            }
            if(line=="LABACTUAL"){''')
    brain.write_text(engine.replace_once(body,'m.set("beliefSeconds",elapsed);','m.flag("combinedBelief",useCombined);m.set("beliefSeconds",elapsed);'))
    search=src/"search.hpp"
    if engine.digest(search)!=engine.digest((ROOT/mech["frozen"]).with_name("search.hpp")):raise ValueError("Lab search differs")
    search.write_text(engine.replace_once(search.read_text(),'Metrics m;m.text("implementation","cpp");','''
        Metrics m;m.text("implementation","cpp");
        if(rounds) {
            std::ostringstream sig;
            sig<<std::hexfloat;
            for(size_t i=0;i<weighted.size();++i) {
                sig<<to_fen(weighted[i].first->board)<<'|'<<weights[i]<<';';
            }
            m.text("beliefRootSignature",sig.str());
        }'''))
    exe=out/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",exe],check=True)
    save(out/"build.json",dict(binary=engine.digest(exe),files={p.name:engine.digest(p) for p in src.iterdir() if p.is_file()}))


def one(p,c,idx,out,fixed):
    src=ROOT/p["frozenExperiment"]
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(src/"model"),
        FOW_PRIOR_PYTHON=str(ROOT/p["modelPython"]),FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
        OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    raw=ROOT/c["folder"]/"replay.json.gz"
    if engine.digest(raw)!=c["replaySha"]:raise ValueError("Replay digest mismatch")
    with gzip.open(raw,"rt") as f: frames=json.load(f)["frames"]
    s=int(c["side"]=="black")
    ply=2*(c["turn"]-1)+s
    # Restore uses seed+1M per seat. Anchor the historical focal native seed;
    # the other seat is a standardized v7 opponent in both branches.
    spec=dict(seed=c["seed"]-s*1000000,ply=ply,prefix=frames[:ply+1])
    dest=out/("fixed" if fixed else "pairs")/str(idx)
    dest.mkdir(parents=True,exist_ok=False)
    branches={}
    with ExitStack() as scope:
        game,parents,receipts=restore(p,spec,out/"brain",8 if fixed else 0,scope)
        if game.clocks!=frames[ply]["clocks"] or game.seat!=s:raise ValueError("Historical clocks or seat differ")
        save(dest/"origin.json",dict(roster=c,clocks=game.clocks,ply=ply,receipts=receipts))
        order=["ordinary","combined"]
        random.Random(p["orderSeed"]+idx).shuffle(order)
        for mode in order:
            with ExitStack() as branch:
                board=copy.deepcopy(game)
                seats,signatures=live.clone(parents,branch)
                if mode=="combined" and fork.lab(seats[s].workers[0],"LATCHBELIEF")!={"enabled":True}:
                    raise ValueError("Failed to arm updater")
                result=live.play(board,seats,ply+1 if fixed else 800)
                row=board.trace[ply] if len(board.trace)>ply else {}
                if row and 'beliefSeconds' in row and row.get("combinedBelief")!=(mode=="combined"):
                    raise ValueError("Incorrect feature activation")
                if fixed:
                    save(dest/(mode+"-first.json"),row)
                    if any(row.get(k) is None for k in KEYS) or row.get("positions")!=c["positions"]:
                        raise ValueError("Fixed-work decision did not reach the archived endpoint")
                    result=result or dict(result="*",reason="fixed-work decision",failedSide=None)
                elif result is None:
                    raise RuntimeError("Unfinished continuation")
                live.log_game(dest,mode,board,result)
                if result["result"]!="*": fork.audit_frames(dict(frames=board.frames,**result),800)
                scores={"1-0":float(s==0),"0-1":float(s==1),"1/2-1/2":.5,"*":None}
                branches[mode]=dict(signature=signatures,clocks=game.clocks,points=scores[result["result"]],
                     outcome=result,targetBeliefSeconds=row.get("beliefSeconds"),move=row.get("move"),
                     plies=len(board.trace)-ply,decision={k:row.get(k) for k in KEYS} if fixed else None)
                save(dest/(mode+".json"),branches[mode])
    a,b=branches["ordinary"],branches["combined"]
    if a["signature"]!=b["signature"] or a["clocks"]!=b["clocks"]:raise ValueError("Fork state discrepancy")
    same=a["decision"]==b["decision"]
    save(dest/"result.json",dict(arms=branches,sameFixedDecision=same if fixed else None))
    return same


def report(rows):
    arms=[r["arms"] for r in rows]
    changes=[a["combined"]["points"]-a["ordinary"]["points"] for a in arms]
    rng=random.Random(2026112341)
    sims=sorted(sum(rng.choices(changes,k=len(changes)))/len(changes) for _ in range(20000))
    return dict(pairs=len(rows),points={k:sum(a[k]["points"] for a in arms) for k in ("ordinary","combined")},
        improved=sum(x>0 for x in changes),regressed=sum(x<0 for x in changes),unchanged=sum(x==0 for x in changes),
        delta=sum(changes)/len(changes),paired95=[sims[499],sims[19499]],
        forfeits={k:sum(bool(a[k]["outcome"].get("failedSide")) for a in arms) for k in ("ordinary","combined")})


def run(p,out):
    for n,h in (p["hashes"]|p["remoteHashes"]).items():
        if engine.digest(ROOT/n)!=h:raise ValueError("Source or artifact changed: "+n)
    if not read(ROOT/p["speedReport"])["passTiming"]:raise ValueError("Speed gate failed")
    out.mkdir(exist_ok=False)
    shutil.copy(PLAN,out/"protocol.json")
    build(p,out)
    allocation=fork.shared.hardware(p["resources"],len(p["cases"]))
    pins=fork.shared.bounded.LANES=allocation["lanes"]
    save(out/"allocation.json",allocation)
    def lane(i,label):
        for idx in range(i,len(p["cases"]),len(pins)):
            log=out/"workers"/label/str(idx)
            task=fork.shared.bounded.run_logged([sys.executable,"-Bu",__file__,label,str(idx)],log,i,timeout=2400)
            if task["returncode"]:
                raise RuntimeError(f"Case {idx} {label}: "+(log/"stderr.txt").read_text()[-800:])
            print(label,idx,"closed",flush=True)
    for label in ("fixed","pairs"):
        with ThreadPoolExecutor(max_workers=len(pins)) as pool:
            list(pool.map(lambda i:lane(i,label),range(len(pins))))
        rows=[read(out/label/str(i)/"result.json") for i in range(len(p["cases"]))]
        if label=="fixed":
            failures=[i for i,r in enumerate(rows) if not r["sameFixedDecision"]]
            save(out/"fixed.json",dict(cases=len(rows),failed=failures))
            if failures:
                save(out/"result.json",dict(stage="fixed-work search parity",failed=failures,games=0))
                return
        else:save(out/"result.json",report(rows))


if __name__=="__main__":
    p=read(PLAN);out=ROOT/p["output"]
    if len(sys.argv)==1:
        with compute_slot(p["id"]):run(p,out)
    else:
        label=sys.argv[1];idx=int(sys.argv[2]);assert label in ("fixed","pairs")
        one(p,p["cases"][idx],idx,out,label=="fixed")
