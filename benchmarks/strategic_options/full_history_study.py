"""Qualify hindsight-guided full-history regeneration on independent frozen-v5 game traces."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.strategic_options.sighting_study import call_kernel,digest,private_segment,summary
from benchmarks.continual_search.resources import hardware

HERE=Path(__file__).resolve().parent
DESIGN=HERE/"full_history_sightings.json"
SOURCE=HERE/"full_history_sightings.cpp"
JOB="sketch5-full-history-sightings-2026-11-17-v1"


def cohorts():
    old=read(HERE/"sighting_recovery.json")
    banned=[old["developmentSource"],*old["holdoutSources"]]
    return banned,["results/"+s for s in read(DESIGN)["sources"]]


def population(source):
    return sorted((g for g in read(ROOT/source/"protocol.json")["games"]
                   if g.get("stage")=="population" and g.get("opponent")=="frozen"),key=lambda g:digest(g["arm"]+"/"+g["id"]))


def game_folder(source,g):
    return ROOT/source/g["arm"]/g["id"]/"game"

def recorded_games(source):
    with (ROOT/source/"attempts.jsonl").open() as stream:
        return {item["game"]["id"] for item in map(json.loads,stream) if item.get("game")}


def opening(frames):
    return digest(" ".join(f["move"] for f in frames[1:9]))


def gather():
    previous,new=cohorts()
    excluded_seeds,excluded_openings=set(),set()
    for source in previous:
        for g in read(ROOT/source/"protocol.json")["games"]:
            if g["stage"]!="population":continue
            frames=read(game_folder(source,g)/"replay.json")["frames"]
            excluded_seeds.add(g["seed"]);excluded_openings.add(opening(frames))
    cases=[]; seen_seats=set();seen_openings=set();supply=Counter()
    for source in new:
        completed=recorded_games(source)
        for g in population(source):
            if g["id"] not in completed:
                supply["plannedWithoutClosedGame"]+=1
                continue
            supply["gamesInspected"]+=1
            folder=game_folder(source,g);side="black" if g["color"]=="white" else "white"
            replay=folder/"replay.json";frames=read(replay)["frames"];op=opening(frames)
            if g["seed"] in excluded_seeds or op in excluded_openings:
                supply["previousOpeningOrSeed"]+=1
                continue
            fp=folder/"opponent.jsonl"
            with fp.open() as stream:
                rows=[(r["ply"],r["currentWorlds"],r["inputClockSeconds"]) for r in map(json.loads,stream)]
            zeros=[(ply,clock) for ply,count,clock in rows if count==0]
            if not zeros:
                supply["noZeroBoardDecision"]+=1
                continue
            if op in seen_openings or (g["seed"],side) in seen_seats:
                supply["duplicateOnset"]+=1
                continue
            seen_openings.add(op);seen_seats.add((g["seed"],side))
            end,clock=zeros[0]
            seen={ply for ply,_,_ in rows}
            cases.append(dict(id=source+"/"+g["arm"]+"/"+g["id"],source=str(folder.relative_to(ROOT)),side=side,seed=g["seed"],
                              split="holdout",opening=op,begin=0,end=end,clock=clock,roots=[chess.STARTING_FEN],replayHash=sha(replay),
                              logHash=sha(fp),initial=private_segment(frames,0,end,side),
                              future=[private_segment(frames,t,t+2,side) for t in (end,end+2) if t+2 in seen]))
    supply["eligible"]=len(cases)
    return cases,dict(supply)


def core_checks(binary):
    # Positive and negative rule probes are independent of all experimental histories.
    count=0
    for fen,moves,side in [(chess.STARTING_FEN,["e2e4","e7e5","g1f3"],"black"),
                           ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",["e1c1"],"white"),
                           ("7k/P7/8/8/8/8/8/1K6 w - - 0 1",["a7a8n"],"white"),
                           ("7k/8/8/3pP3/8/8/8/K7 w - d6 0 1",["e5d6"],"white"),
                           (chess.STARTING_FEN,["g1f3","g8f6","f3g1","f6g8"],"white")]:
        b=FowBoard(fen);views=[observation(b,side=="white")];own=[]
        for m in moves:
            own.append(m if b.turn==(side=="white") else "-")
            b.push_uci(m);views.append(observation(b,side=="white"))
        for guided in (False,True):
            report,ends=call_kernel(binary,side,dict(views=views,own=own),[dict(fen=fen,earlier=[])],[],guided,2.,155)
            assert ends and report["firstWitnessSeconds"] is not None
            if len(moves)==1:
                assert b.fen(en_passant="fen",promoted=True) in {r["fen"] for r in ends}
            count+=1
    # The arrival at f3 repeats the same position for the third time and cannot be a current decision.
    b=FowBoard();v0=observation(b,True);b.push_uci("g1f3")
    past=["rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b KQkq - 1 1",
          chess.STARTING_FEN,"rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b KQkq - 5 3"]
    b=FowBoard(chess.STARTING_FEN.replace("0 1","8 5"));fen=b.fen(en_passant="fen");b.push_uci("g1f3")
    _,ends=call_kernel(binary,"white",dict(views=[v0,observation(b,True)],own=["g1f3"]),
                       [dict(fen=fen,earlier=past)],[],True,1.,156)
    assert not ends
    return count+1


def lane(cases,binary,cpu):
    os.sched_setaffinity(0,{cpu})
    rows=[]
    for c in cases:
        seed=int(digest(c["id"])[:16],16);arms={}
        for arm in (("guided","unguided") if seed%2 else ("unguided","guided")):
            budget=min(4.,c["clock"]/3)
            assert budget>.020
            start=[dict(fen=chess.STARTING_FEN,earlier=[])]
            first,boards=call_kernel(binary,c["side"],c["initial"],start,[],arm=="guided",budget-.020,seed)
            arms[arm]=dict(initial=first,follow=[],budget=budget)
            for segment in c["future"]:
                if not boards:break
                receipt,boards=call_kernel(binary,c["side"],segment,boards,[],False,.480,seed)
                arms[arm]["follow"].append(receipt)
        rows.append(dict(id=c["id"],seed=c["seed"],side=c["side"],split="holdout",end=c["end"],
                         futureTurns=len(c["future"]),arms=arms))
    return rows


def compile_and_check(binary):
    flags=["c++","-std=c++17","-O3",str(SOURCE),"-o",str(binary)]
    subprocess.run(flags,check=True)
    return dict(flags=flags,sha256=sha(binary),refereeCases=core_checks(binary),
                compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0])


def register():
    prior=read(ROOT/read(DESIGN)["previous"])
    banned,new=cohorts()
    inputs={}
    for source in [*banned,*new]:
        inputs[source+"/protocol.json"]=sha(ROOT/source/"protocol.json")
        if source in new:
            inputs[source+"/attempts.jsonl"]=sha(ROOT/source/"attempts.jsonl")
            completed=recorded_games(source)
        for g in read(ROOT/source/"protocol.json")["games"]:
            if g["stage"]!="population" or source in new and g["opponent"]!="frozen":continue
            if source in new and g["id"] not in completed:continue
            files=[game_folder(source,g)/"replay.json"]
            if source in new:files.append(game_folder(source,g)/"opponent.jsonl")
            for f in files:inputs[str(f.relative_to(ROOT))]=sha(f)
    files=[SOURCE,Path(__file__).resolve(),DESIGN,ROOT/read(DESIGN)["previous"]]
    source_pins={**prior["hashes"],**{str(f.relative_to(ROOT)):sha(f) for f in files}}
    plan=dict(id=JOB,registeredAt=datetime.now(timezone.utc).isoformat(),runner=str(Path(__file__).resolve().relative_to(ROOT)),
              resources=prior["resources"],python=prior["python"],output="results/"+JOB,hashes=source_pins,remoteHashes=inputs)
    with (ROOT/"benchmarks/plans"/(JOB+".json")).open("x") as stream:
        json.dump(plan,stream,indent=2);stream.write("\n")
    print(JOB,len(inputs),"frozen inputs")


def run(p):
    out=ROOT/p["output"]
    with compute_slot(p["id"]):
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        try:
            pins={**p["hashes"],**p["remoteHashes"]}
            for name,h in pins.items():assert sha(ROOT/name)==h,name
            binary=out/"recover"
            save(out/"build.json",compile_and_check(binary))
            cases,supply=gather()
            save(out/"cases.json",cases)
            hardware_info=hardware(p["resources"],min(len(cases),24))
            save(out/"hardware.json",hardware_info)
            cores=[l[0] for l in hardware_info["lanes"]]
            with ProcessPoolExecutor(max_workers=len(cores)) as pool:
                blocks=list(pool.map(lane,[cases[i::len(cores)] for i in range(len(cores))],[str(binary)]*len(cores),cores))
            rows=[r for b in blocks for r in b]
            save(out/"sealed.json",rows)
            # Count paired persistence with the shared descriptive reducer. This protocol has a separate time allowance.
            review=summary(cases,rows)["holdout"]
            review["budgetErrors"]=sum(
                int(a["initial"]["processSeconds"]>a["budget"]+.02)+sum(f["processSeconds"]>.52 for f in a["follow"])
                for r in rows for a in r["arms"].values())
            arms=review["arms"]
            review["passed"]=review["fullFollowup"]>=12 and not review["budgetErrors"] and arms["guided"]["initial"]>arms["unguided"]["initial"] and arms["guided"]["twoTurns"]>=arms["unguided"]["twoTurns"]+3
            for name,h in pins.items():assert sha(ROOT/name)==h,name
            save(out/"review.json",dict(supply=supply,bySplit=dict(holdout=review),sealed=sha(out/"sealed.json"),
                                        inputs=sha(out/"cases.json"),binary=sha(binary),workers=len(cores)))
        except BaseException as e:
            save(out/"failure.json",dict(error=repr(e)));raise


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--register",action="store_true")
    ap.add_argument("--local-preflight",type=Path)
    ap.add_argument("--plan",type=Path)
    args=ap.parse_args()
    if args.register:
        with compute_slot("register the full-history generator's blind comparison"):
            register()
    elif args.local_preflight:
        with compute_slot("verify the full-history generator's rules and full-path draws"):
            args.local_preflight.parent.mkdir(parents=True,exist_ok=True)
            print(compile_and_check(args.local_preflight))
    else:run(read(args.plan))
