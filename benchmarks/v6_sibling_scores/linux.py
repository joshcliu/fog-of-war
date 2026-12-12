"""Run the verified evaluator behind the untouched submitted V6 brain and supervisor."""
from collections import Counter
import json
import math
import os
from pathlib import Path
import shutil
import signal
import statistics
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_sibling_scores import build, qualify
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import read, write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_misty_transfers import isolation
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v6_paired_preference.playing_match import fixtures
from benchmarks.v6_phase_clock.matrix import interval

SIDES=("white","black")


def qualify_linux(plan,out,engine):
    signal.signal(signal.SIGALRM,qualify.timeout)
    assert read(ROOT/plan["localGate"])["summary"]["passed"]
    cases=read(ROOT/plan["roster"])
    assert len(cases)==24
    native=ROOT/plan["stockfish"]
    reports=[]
    for i,case in enumerate(cases):
        order=["off0","on0","on1","off1"] if i%2==0 else ["on0","off0","off1","on1"]
        scores={key:qualify.run(engine,key.startswith("on"),case["boards"]) for key in order}
        scores["released"]=qualify.run(native,False,case["boards"])
        reports.append(qualify.audit(case,scores))
    speed=statistics.median(1-r["candidateSeconds"]/r["ordinarySeconds"] for r in reports)
    loss=statistics.mean(r["meanLoss"] for r in reports)
    regrets=[v for r in reports for v in r["regrets"]]
    within=sum(v<=.05 for v in regrets)/len(regrets)
    summary=dict(cases=reports,speedSaving=speed,meanLoss=loss,withinTolerance=within,
                 passed=speed>=.20 and loss<=.025 and within>=.95)
    shared.save(out/"linux-gate.json",summary)
    if not summary["passed"]:
        return False
    src=(ROOT/plan["reserveBrain"]).parent/"sources"
    probe=out/"evaluator-probe"
    subprocess.run(["c++","-std=c++17","-O2","-pthread",src/"obscuro.cpp","-o",probe],check=True)
    fens=["k3r3/8/8/8/8/8/8/4K2R w K - 0 1","4k2r/8/8/8/8/8/8/K3R3 b k - 0 1",
          "k7/6P1/8/8/8/8/8/4K3 w - - 0 1","k7/8/8/3pP3/8/8/8/4K3 w - d6 0 1"]
    channels={}
    for mode,path in (("released",native),("off",engine),("on",engine)):
        stdout=subprocess.check_output([probe,"--probe","evaluate","--engine",path],input="\n".join(fens)+"\n",
                    env={**os.environ,build.SWITCH:str(int(mode=="on"))},text=True,timeout=60)
        rows=list(map(json.loads,stdout.splitlines()))
        assert len(rows)==len(fens)
        for ix,(fen,row) in enumerate(zip(fens,rows,strict=True)):
            board=referee.FowBoard(fen)
            assert set(row["values"])=={m.uci() for m in referee.fow_moves(board)}
            for m in referee.fow_moves(board):
                child=board.copy()
                child.push(m)
                result=referee.outcome(child,Counter())
                if result:
                    value={"1-0":1,"0-1":-1,"1/2-1/2":0}[result[0]]
                    assert row["values"][m.uci()]==value
                assert math.isfinite(row["values"][m.uci()])
            if ix<=1:
                assert row["castles"]>=ix+1
        channels[mode]=rows
    assert channels["released"]==channels["off"]
    shared.save(out/"fog-rules.json",channels)
    return True


def play(plan,dest):
    spec=read(dest/"spec.json")
    clock=plan["safetyClock"] if spec["stage"]=="safety" else plan["clock"]
    commands=[]
    for side in SIDES:
        focal=side==spec["color"]
        settings=dict(plan,stockfish=plan["output"]+"/stockfish14") if focal else plan
        args=command(settings,"reserve",spec[side+"Seed"],dest/(side+".jsonl"))
        commands.append(["env",f"{build.SWITCH}={int(focal and spec['arm']=='singleton')}",*args])
    names=[spec["arm"] if side==spec["color"] else "submitted-v6" for side in SIDES]
    shared.save(dest/"receipt.json",dict(commands=commands,clock=clock))
    events=[]
    with (patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),
          patch.object(turn_isolation,"GroupControl",isolation.PreserveStops)):
        bot=shared.limited_bot(shared.isolated_bot(referee.Bot,events),ROOT/plan["output"]/"slots",6,dest/"startup.jsonl")
        with patch.object(referee,"Bot",bot):
            game=referee.run_match(*commands,base=clock[0],increment=clock[1],match_id=spec["id"],
                                   white_name=names[0],black_name=names[1])
    write_gz(dest/"replay.json.gz",game)
    write_gz(dest/"isolation.json.gz",events)
    audit_replay(game,clock)
    seats={}
    for idx,side in enumerate(SIDES):
        log=dest/(side+".jsonl")
        rows=list(map(json.loads,log.read_bytes().splitlines())) if log.is_file() else []
        moves=[f["move"] for f in game["frames"][1+idx::2]]
        assert len(moves)-1<=len(rows)<=len(moves)+int(game.get("failedSide")==side)
        rows=rows[:len(moves)]
        assert [r["move"] for r in rows]==moves[:len(rows)]
        searches=[r for r in rows if "pmax" in r]
        seats[side]=dict(sources=dict(Counter(r["decisionSource"] for r in rows)), policies=len(searches),
                         iterations=sum(r["iterations"] for r in searches),expansions=sum(r["expansions"] for r in searches),
                         maxCumulativeEngineCalls=max((r["stockfishCalls"] for r in searches),default=0),
                         searchedSeconds=sum(r["searchSeconds"] for r in searches), missingFinal=len(moves)-len(rows))
        if log.exists():
            shared.compress(log)
    pts={"1-0":float(spec["color"]=="white"),"0-1":float(spec["color"]=="black"),"1/2-1/2":.5}
    shared.save(dest/"score.json",dict(**spec,points=pts[game["result"]],failedSide=game.get("failedSide"),
                                       plies=len(game["frames"])-1,reason=game["reason"],seats=seats))


def summarize(plan,stage,rows):
    roster={r["id"]:r for r in fixtures(plan,stage)}
    assert len(rows)==len(roster) and {r["id"] for r in rows}==roster.keys()
    assert all(all(r[k]==v for k,v in roster[r["id"]].items()) for r in rows)
    rates={}; arms={}
    for name in plan["arms"]:
        arm=[r for r in rows if r["arm"]==name]
        seeds=sorted({r["seed"] for r in arm})
        rates[name]=[sum(r["points"] for r in arm if r["seed"]==s)/2 for s in seeds]
        arms[name]=dict(games=len(arm),points=sum(r["points"] for r in arm),score=interval(rates[name]),
                         wdl=[sum(r["points"]==p for r in arm) for p in (1,.5,0)],
                         forfeits=sum(bool(r["failedSide"]) for r in arm),
                         work={key:sum(r["seats"][r["color"]][key] for r in arm) for key in
                               ("policies","expansions","iterations","searchedSeconds","maxCumulativeEngineCalls")})
    gain=interval([a-b for a,b in zip(rates["singleton"],rates["control"],strict=True)])
    return dict(arms=arms,pairedGain=gain,targetMet=stage=="match" and arms["singleton"]["points"]>=37.5
                and gain["estimate"]>0 and not any(r["failedSide"] for r in rows))


def main(plan,protocol):
    assert state()==1
    for f,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        assert shared.sha(ROOT/f)==pin,f
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol,out/"protocol.json")
    binary=build.build(out,ROOT/".build"/plan["id"])
    if not qualify_linux(plan,out,binary):
        print("Linux engineering gate closed",flush=True)
        return
    ids={str(path.relative_to(ROOT)):shared.sha(path) for path in (binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"])}
    shared.save(out/"binaries.json",ids)
    alloc=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    lanes=shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    def worker(spec,lane):
        folder=out/spec["stage"]/spec["id"]
        folder.mkdir(parents=True,exist_ok=False)
        shared.save(folder/"spec.json",spec)
        rc=shared.bounded.run_logged([sys.executable,"-Bu",__file__,protocol,folder],folder/"worker",lane,timeout=3600)
        if rc["returncode"]:
            raise RuntimeError((folder/"worker/stderr.txt").read_text()[-1600:])
        return read(folder/"score.json")
    def closed(r):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(r),file=f)
    for stage in ("safety","match"):
        jobs=fixtures(plan,stage)
        shared.save(out/(stage+"-fixtures.json"),jobs)
        rows=shared.schedule(jobs,lanes,worker,closed)
        result=summarize(plan,stage,rows)
        shared.save(out/(stage+"-summary.json"),result)
        if any(shared.sha(ROOT/f)!=pin for f,pin in ids.items()) or any("startup" in r["reason"].lower() for r in rows):
            raise ValueError("Provenance or startup failure")
        if stage=="safety" and any(r["failedSide"] or r["seats"][r["color"]]["maxCumulativeEngineCalls"]==0 for r in rows):
            raise ValueError("Safety or evaluator activation failure")


if __name__=="__main__":
    protocol=Path(sys.argv[1]).resolve()
    plan=read(protocol)
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            main(plan,protocol)
