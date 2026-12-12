"""Compare four one-turn search budgets from copies of both live private players."""
from collections import defaultdict
from contextlib import ExitStack
import copy
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_forced_pairs.family import lab, seats_for
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import opening_credit_field as field
from benchmarks.v6_phase_clock.matrix import interval

ROOT = field.ROOT
save, read = field.save, field.read


def build(p, dest):
    source = dest/"sources"
    shutil.copytree(ROOT/p["frozenExperiment"]/"sources",source)
    snapshot = (ROOT/"benchmarks/v6_live_forks/snapshot.hpp").read_text()
    snapshot = replace(snapshot,"const Fallback& fallback,bool empty){",
                       "const Fallback& fallback,bool empty,std::unique_ptr<PlacementClient>& model,bool side){")
    snapshot = replace(snapshot,"    const pid_t child=fork();", """    std::vector<std::string> events;
    const bool has_model=bool(model);
    if(has_model){events=model->events;model.reset();agent->search->sampler_client=nullptr;}
    const pid_t child=fork();""")
    snapshot = replace(snapshot,"    std::cout<<", """    if(has_model){
        model=std::make_unique<PlacementClient>(side);
        model->events=events;
        if(!events.empty())model->evaluate(std::vector<Placement>(1),now()+15.);
        agent->search->sampler_client=model.get();
    }
    std::cout<<""")
    (source/"snapshot.hpp").write_text(snapshot)
    brain = source/"brain.cpp"
    code=replace(brain.read_text(),"int main(", '#include "snapshot.hpp"\nint main(')
    code=replace(code,"        bool empty=false;","        bool empty=false; int next_bonus=0;")
    code=replace(code,"            size_t seq,count;",'''            if(line.rfind("LABSNAP ",0)==0){
                lab::snapshot(line.substr(8),bot.get(),fallback,empty,model,side);continue;
            }
            if(line.rfind("LABDOSE ",0)==0){
                next_bonus=std::stoi(line.substr(8));
                if(next_bonus!=0 && next_bonus!=1 && next_bonus!=2 && next_bonus!=4)throw std::runtime_error("invalid fork dose");
                std::cout<<"{\\"dose\\":"<<next_bonus<<"}"<<std::endl;continue;
            }
            const int bonus=next_bonus;next_bonus=0;
            size_t seq,count;''')
    code=replace(code,"                        auto result=bot->search->solve",
                  "                        bot->search->fork_bonus=bonus;\n                        auto result=bot->search->solve")
    brain.write_text(code)
    search=source/"search.hpp"
    code=replace(search.read_text(),"    Recall& recall;","    Recall& recall;\n    int fork_bonus=0;")
    code=replace(code,"        double loop_end=","        if(!rounds)seconds+=fork_bonus/1.1;\n        double loop_end=")
    search.write_text(code)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",brain,"-o",dest/"brain"],check=True)
    save(dest/"build.json",dict(brain=field.digest(dest/"brain"),sources={f.name:field.digest(f) for f in source.iterdir() if f.is_file()}))


def worker(p, dest):
    spec=read(dest/"spec.json")
    forkdir=ROOT/p["output"]/"forks"
    env=dict(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(ROOT/p["frozenExperiment"]/"model"),
             FOW_PRIOR_PYTHON=str(ROOT/p["modelPython"]),FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
             OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    os.environ.update(env)
    fixed=spec["contract"]
    seat=spec["side"]
    ply=2*(spec["turn"]-1)+seat
    with ExitStack() as scope:
        parent=seats_for(dict(output=str(forkdir),stockfish=p["stockfish"]),dict(side=seat,opponent="candidate"),spec["seed"],scope,fixed)
        game=live.Game()
        finish=live.play(game,parent,ply)
        if finish or any(s.context is None for s in parent) or game.clocks[seat]<96:
            save(dest/"audited.json",dict(spec=spec,eligible=False,end=finish,clocks=game.clocks,
                                          reason="terminal" if finish else "busy or low bank"))
            return
        assert game.seat==seat
        live.log_game(dest,"origin",game,dict(result="*",reason="unmodified private prefix"))
        signature=None
        rows=[]
        for index,dose in enumerate(spec["order"]):
            with ExitStack() as branch:
                board=copy.deepcopy(game)
                actors,receipts=live.clone(parent,branch)
                if signature is None:
                    signature=receipts
                assert receipts==signature and board.clocks==game.clocks
                assert lab(actors[seat].workers[0],f"LABDOSE {dose}")=={"dose":dose}
                start=len(board.trace)
                row,failed=live.decide(board,actors)
                result=failed
                if not result:
                    result=live.commit(board,row)
                if not result:
                    result=live.play(board,actors,start+4 if fixed else 800)
                if not fixed and result is None:
                    raise RuntimeError("Fork reached research horizon")
                result=result or dict(result="*",reason="fixed-work qualification",failedSide=None)
                live.log_game(dest,f"branch-{index}-{dose}",board,result)
                if result["result"]!="*":
                    audit_frames(dict(frames=board.frames,**result),800)
                points={"*":None,"1/2-1/2":.5,"1-0":float(seat==0),"0-1":float(seat==1)}[result["result"]]
                moves=[r["move"] for r in board.trace[start:]]
                rows.append(dict(dose=dose,points=points,outcome=result,first=row,
                                 moves=moves if fixed else moves[:1],plies=len(moves)))
                save(dest/"branches.json",rows)
        if fixed:
            assert rows[0]["moves"]==rows[1]["moves"] and rows[0]["first"]["strategy"]==rows[1]["first"]["strategy"]
            assert rows[0]["outcome"]==rows[1]["outcome"]
        save(dest/"audited.json",dict(spec=spec,eligible=True,clocks=game.clocks,signatures=signature,branches=rows))


def run(p, path, out, lanes):
    dest=out/"forks"
    dest.mkdir()
    build(p,dest)
    roster=[]
    for i in range(24):
        order=[0,1,2,4]
        random.Random(p["forkSeed"]+i).shuffle(order)
        roster.append(dict(id=f"origin-{i:02d}",seed=p["forkSeed"]+i,side=i%2,turn=(5,13,21)[(i//2)%3],
                           contract=False,order=order))
    save(dest/"roster.json",roster)
    def play(spec,lane):
        work=dest/spec["id"]
        work.mkdir(exist_ok=False)
        save(work/"spec.json",spec)
        receipt=field.bank.shared.bounded.run_logged([sys.executable,"-Bu",Path(__file__).with_name("scheduled_trials.py"),
                    path,"--fork",work],work/"worker",lane,timeout=3600)
        if receipt["returncode"]:
            raise RuntimeError((work/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True,row=read(work/"audited.json"))
    for side in range(2):
        result=play(dict(id=f"contract-{side}",seed=p["forkSeed"]-2+side,side=side,turn=5,
                         contract=True,order=[0,0]),side%len(lanes))
        assert result["row"]["eligible"]
    def publish(r):
        with (dest/"closed.jsonl").open("a") as f:
            print(json.dumps(r),file=f)
    result=field.bank.shared.schedule(roster,lanes[:8],play,publish)
    if len(result)!=len(roster) or not all(r["ok"] for r in result):
        raise RuntimeError("Incomplete fork study; see closed.jsonl")
    groups=defaultdict(list)
    for item in result:
        r=item["row"]
        if r["eligible"]:
            arms={b["dose"]:b for b in r["branches"]}
            for dose,arm in arms.items():
                groups[dose].append((r["spec"]["turn"],arm["points"],arm["points"]-arms[0]["points"],
                                     arm["moves"][:1]!=arms[0]["moves"][:1],arm["outcome"]["failedSide"]))
    scores={d:dict(total=sum(r[1] for r in cases),n=len(cases),changed=sum(r[3] for r in cases),
                   gain=interval([r[2] for r in cases]),forfeits=sum(bool(r[4]) for r in cases),
                   byTurn={t:sum(r[1] for r in cases if r[0]==t) for t in (5,13,21)})
            for d,cases in groups.items()}
    save(dest/"result.json",dict(origins=len(result),scores=scores))
