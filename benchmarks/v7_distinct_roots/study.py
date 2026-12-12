"""Test the exact-state diversity of v7's on-history roots while keeping its carry."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
import gzip
import json
import os
import random
import shutil
import subprocess
import sys

from benchmarks.v7_opening_clocks import branch_playing as population
from benchmarks.v7_opening_clocks import branch_preparation as prior
from benchmarks.v7_opening_clocks.phase_profile import clocks
from benchmarks.v7_opening_clocks.prepared_reply_study import referee

base = prior.base
HERE = Path(__file__).resolve().parent
DESIGN = HERE / "protocol.json"
PLAN = base.read(DESIGN)
OUT = base.ROOT / "results" / PLAN["id"]
OPPONENTS = ("v7", "adaptive", "capture")


def build():
    select = base.read(base.ROOT / "submission/selected/current.json")
    archive = base.ROOT/select["archive"]
    assert base.hash_file(archive)==select["sha256"]==PLAN["release"] and select["arenaVersion"]==7
    pins = base.read(base.OUT/"build.json")
    assert base.hash_file(base.OUT/"pristine")==pins["pristine"] and base.hash_file(base.ENGINE)==pins["stockfish"]
    shutil.copyfile(base.OUT/"pristine", OUT/"pristine")
    (OUT/"pristine").chmod(0o755)
    source = OUT/"sources"
    source.mkdir()
    with ZipFile(archive) as z:
        for file in z.namelist():
            if file.startswith("native/") and not file.endswith("/"):
                (source/Path(file).name).write_bytes(z.read(file))
            if file.startswith("benchmarks/") and file.endswith(".py"):
                module=OUT/"inference"/file
                module.parent.mkdir(parents=True,exist_ok=True)
                module.write_bytes(z.read(file))
        assert z.read("player.py")==Path(base.player.__file__).read_bytes()
        for name, digest in pins["models"].items():
            assert base.hash_file(base.MODEL/name)==digest==sha256(z.read("model/"+name)).hexdigest()
    frozen_adaptive = base.read(population.ADAPTIVE/"snapshot.json")["files"]
    for name in ("reference/assets/obscuro","reference/assets/stockfish14"):
        assert base.hash_file(population.ADAPTIVE/name)==frozen_adaptive[name]
    shutil.copyfile(HERE/"coverage.inc",source/"coverage.inc")
    h = source/"search.hpp"
    s = base.replace(h.read_text(), '#include "client.hpp"', '#include <set>\n#include "client.hpp"')
    s = base.replace(s,'    void construct(const Pool& belief,Hist history) {',
                     '#include "coverage.inc"\n    void construct(const Pool& belief,Hist history) {')
    s = base.replace(s,'        size_t wanted=goal>in_actual?goal-in_actual:0;', '''        const size_t old_wanted=goal>in_actual?goal-in_actual:0;
        const size_t covered=distinct_floor?represented.size():in_actual;
        size_t wanted=goal>covered?goal-covered:0;
        carried_paths=in_actual; carried_states=represented.size();
        old_request=old_wanted; new_request=wanted;
        inspected_floor=report_floor && !old_wanted && wanted;
        if(inspected_floor){
            carried_cover=FloorCoverage{}; fresh_cover=FloorCoverage{};
            for(const auto& state:represented)carried_cover.observe(state,me);
        }''')
    s = base.replace(s,'        carried=next.size();', '''        if(inspected_floor)
            for(const auto& sample:picked)fresh_cover.observe(belief.states[sample.index],me);
        carried=next.size();''')
    s = base.replace(s,'        m.set("positions",belief.states.size());', '''        if(distinct_floor){
            m.set("floorPaths",carried_paths); m.set("floorStates",carried_states);
            m.set("floorOldWanted",old_request); m.set("floorWanted",new_request);
            if(inspected_floor){carried_cover.log(m,"old");fresh_cover.log(m,"extra");}
        }
        m.set("positions",belief.states.size());''')
    h.write_text(s)
    cpp=source/"brain.cpp"
    c=base.replace(cpp.read_text(),'        bool empty=false;', '''        const char* flag=std::getenv("FOGITOS_DISTINCT_ROOTS");
        const std::string floor_mode=flag?flag:"off";
        if(floor_mode!="off" && floor_mode!="on" && floor_mode!="diagnose")throw std::runtime_error("unknown distinct-root mode");
        bool empty=false;''')
    cpp.write_text(base.replace(c,'                        auto result=bot->search->solve', '''                        bot->search->distinct_floor=floor_mode!="off";
                        bot->search->report_floor=floor_mode=="diagnose" && !prefix;
                        auto result=bot->search->solve'''))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(cpp),"-o",str(OUT/"probe")],check=True)
    base.save(OUT/"build.json",dict(archive=select["sha256"],models=pins["models"],pristine=pins["pristine"],
              stockfish=pins["stockfish"],probe=base.hash_file(OUT/"probe"),protocol=base.hash_file(DESIGN),
              code=base.hash_file(Path(__file__)),native={n.name:base.hash_file(n) for n in source.iterdir()},
              referee=base.hash_file(Path(referee.__file__)),adaptive={k:v for k,v in frozen_adaptive.items() if k in
              ("reference/assets/obscuro","reference/assets/stockfish14")}))


def review(game, trace, side, mode, horizon):
    board=referee.FowBoard()
    repetitions=Counter({referee.position_key(board):1})
    turns=clocks(game,side)
    clocks(game,"white" if side=="black" else "black")
    assert abs(len(turns)-len(trace))<=1 or game.get("failedSide")
    assert game["frames"][0]==referee.make_frame(board,[180.,180.])
    events=[]
    for ply,frame in enumerate(game["frames"][1:]):
        assert referee.outcome(board,repetitions) is None
        if board.turn==(side=="white") and ply//2 < len(trace):
            k=ply//2
            row=trace[k]
            assert row["decision"]==k+1 and row["move"]==frame["move"] and abs(row["bank"]-turns[k]["bank"])<.0001
            if row["decisionSource"]=="search":
                assert ("floorWanted" in row)==(mode!="off")
            if "floorWanted" in row:
                target=min(32,row["positions"])
                paths,states=row["floorPaths"],row["floorStates"]
                assert 0<=states<=paths and row["rootWorlds"]==paths+row["freshWorlds"]
                assert row["floorOldWanted"]==max(0,target-paths)
                wanted=row["floorWanted"]
                assert wanted==max(0,target-states) and row["freshWorlds"]==wanted
                if wanted>row["floorOldWanted"]:
                    event=dict(turn=k+1,requested=wanted,oldRequest=row["floorOldWanted"],paths=paths,states=states,
                               samplerSeconds=row["samplerSeconds"],choice=row["move"])
                    if mode=="diagnose" and row["floorOldWanted"]==0:
                        kings=set(map(int,row["oldKings"].split()))
                        fresh=set(map(int,row["extraKings"].split()))
                        enemy=board.king(not board.turn)
                        assert enemy is not None
                        actor=board.turn
                        actual=set()
                        legal=referee.fow_moves(board)
                        for m in legal:
                            board.push(m)
                            if board.king(not actor) is not None and board.is_attacked_by(not actor,board.king(actor)):
                                actual.add(m.uci())
                            board.pop()
                        more=set(row["extraThreats"].split())-set(row["oldThreats"].split())
                        assert more<={m.uci() for m in legal}
                        event.update(newTrueKing=enemy in fresh-kings,newTrueThreats=sorted(more & actual),
                                     newFalseThreats=sorted(more-actual),newFalseKingSquares=sorted((fresh-kings)-{enemy}),
                                     chosenNewlyUnsafe=row["move"] in more & actual)
                    events.append(event)
        action=board.parse_uci(frame["move"])
        assert action in referee.fow_moves(board)
        board.push(action)
        repetitions[referee.position_key(board)]+=1
        assert referee.make_frame(board,frame["clocks"],frame["move"])==frame
    end=referee.outcome(board,repetitions)
    if game.get("failedSide"):
        assert end is None and game["result"]==("0-1" if game["failedSide"]=="white" else "1-0")
    elif not end:
        assert horizon==56 and len(game["frames"])==57 and game["reason"]=="Move limit reached" and game["result"]=="1/2-1/2"
    else:
        assert end==(game["result"],game["reason"])
    return events


def run(spec):
    stage,mode,opp,seed,side=spec
    horizon=56 if stage=="safety" else 800
    gid=f"{opp}-{seed}-{side}-{mode}"
    dest=OUT/stage/gid
    dest.mkdir(parents=True)
    focal_seed=seed+(1000000 if side=="black" else 0)
    other_seed=seed+(1000000 if side=="white" else 0)
    a=["env","FOGITOS_DISTINCT_ROOTS="+mode,sys.executable,str(Path(base.player.__file__)),
       "--brain",str(OUT/"probe"),"--role","candidate","--engine",str(base.ENGINE),
       "--seed",str(focal_seed),"--metrics",str(dest/"focal.jsonl")]
    b=population.actor(opp,other_seed,dest/"opponent.jsonl")
    commands=[a,b] if side=="white" else [b,a]
    names=[mode,opp] if side=="white" else [opp,mode]
    base.save(dest/"commands.json",commands)
    game=referee.run_match(*commands,base=180,increment=2,max_plies=horizon,match_id=gid,
                           white_name=names[0],black_name=names[1])
    with gzip.open(dest/"replay.json.gz","xt") as f:
        json.dump(game,f)
    file=dest/"focal.jsonl"
    trace=list(map(json.loads,file.read_text().splitlines())) if file.is_file() else []
    events=review(game,trace,side,mode,horizon)
    points=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(side=="white"))
    row=dict(id=gid,opponent=opp,seed=seed,side=side,mode=mode,forfeit=game.get("failedSide"),
             reason=game["reason"],points=points if stage=="field" else None,events=events)
    base.save(dest/"audit.json",row)
    return row


def stage(name,seed,count,modes):
    roster=[(name,mode,opp,seed+i*100+j,side) for i,opp in enumerate(OPPONENTS)
            for j in range(count) for mode in modes for side in base.SIDE]
    random.Random(seed).shuffle(roster)
    base.save(OUT/(name+"-roster.json"),roster)
    rows=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(run,s):s for s in roster}
        for job in as_completed(jobs):
            try:
                row=job.result()
            except Exception as exc:
                for pending in jobs:
                    pending.cancel()
                base.save(OUT/(name+"-failure.json"),dict(spec=jobs[job],error=repr(exc),finished=len(rows)))
                raise
            rows.append(row)
            with (OUT/(name+"-closed.jsonl")).open("a") as f:
                print(json.dumps(row),file=f)
            print(row["id"],len(row["events"]),flush=True)
    return rows


def main():
    OUT.mkdir(exist_ok=False)
    shutil.copy2(DESIGN,OUT/"protocol.json")
    build()
    os.environ.update(FOGITOS_DISTINCT_ROOTS="off",FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",
                      FOW_PRIOR_MODEL=str(base.MODEL),FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(OUT/"inference/benchmarks/v6_tactical_sampler/server.py"),
                      OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    with patch.object(base,"OUT",OUT):
        base.parity()
    rows=stage("safety",2473703001,1,["diagnose"])
    exposed=[r for r in rows if r["events"]]
    events=[e for r in rows for e in r["events"] if "newTrueKing" in e]
    recovered=sum(bool(e["newTrueKing"] or e["newTrueThreats"]) for e in events)
    passed=(len(exposed)>=3 and len({r["opponent"] for r in exposed})>=2 and recovered>0 and not any(r["forfeit"] for r in rows))
    safety=dict(advance=passed,games=len(rows),exposedGames=len(exposed),zeroDrawTurns=len(events),improvedCoverageTurns=recovered,
                newTrueThreats=sum(len(e["newTrueThreats"]) for e in events),newFalseThreats=sum(len(e["newFalseThreats"]) for e in events),
                newTrueKings=sum(e["newTrueKing"] for e in events),forfeits=[r["id"] for r in rows if r["forfeit"]])
    base.save(OUT/"safety.json",safety)
    if not passed:
        return
    rows=stage("field",2473713001,4,["off","on"])
    table={o:{a:sum(r["points"] for r in rows if (r["opponent"],r["mode"])==(o,a)) for a in ("off","on")} for o in OPPONENTS}
    diffs={o:v["on"]-v["off"] for o,v in table.items()}
    failures=[r["id"] for r in rows if r["forfeit"]]
    base.save(OUT/"result.json",dict(games=len(rows),points=table,gain=diffs,forfeits=failures,
              advance=not failures and diffs["v7"]>0 and min(diffs.values())>=0 and sum(diffs.values())>=2))


if __name__=="__main__":
    with base.compute_slot(PLAN["id"]):
        main()
