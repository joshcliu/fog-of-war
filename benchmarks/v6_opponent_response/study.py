"""Test a private opponent forecast inside submitted v6's equilibrium search."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_opponent_response.build import build
from benchmarks.v6_phase_clock import contracts,matrix,replication

shared=matrix.shared
SIDES=("white","black")

def read(path):
    return json.loads(path.read_bytes())

def certify(plan,out):
    corpus=ROOT/plan["examples"]
    rows=[json.loads(line) for line in corpus.read_bytes().splitlines()]
    payload="".join(f'{int(r["side"])} {r["previous"]} {len(r["menu"])} {r["view"]} {r["before"]} '+
                    " ".join(r["menu"])+"\n" for r in rows)
    check=subprocess.run([out/"check"],input=payload,text=True,capture_output=True,check=True)
    err=0.
    for example,line in zip(rows,check.stdout.splitlines(),strict=True):
        expected=example["expected"]
        err=max(err,max(abs(float(x)-y) for x,y in zip(line.split(),expected,strict=True)))
    assert len(rows)>=100 and err<1e-6
    return dict(positions=len(rows),maxError=err)

def game(plan,dest):
    spec=read(dest/"spec.json")
    seat=SIDES.index(spec["color"])
    clock=plan["safetyClock"] if spec["stage"]=="safety" else plan["clock"]
    flags=[i==seat and spec["arm"]=="response" for i in range(2)]
    out=ROOT/plan["output"]
    commands=[]
    for i,color in enumerate(SIDES):
        role=spec["arm"] if seat==i else "reserve"
        argv=command(plan,role,spec[color+"Seed"],dest/(color+".jsonl"))
        commands.append(["env","FOW_PRIVATE_RESPONSE="+str(int(flags[i])),*argv])
    shared.save(dest/"receipt.json",dict(commands=commands,clock=clock))
    events=[]
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),patch.object(turn_isolation,"GroupControl",isolation.PreserveStops):
        actor=shared.limited_bot(shared.isolated_bot(referee.Bot,events),out/"slots",6,dest/"startup.jsonl")
        with patch.object(referee,"Bot",actor):
            replay=referee.run_match(*commands,base=clock[0],increment=clock[1],match_id=spec["id"],
                white_name=spec["arm"] if seat==0 else "submitted-v6",black_name=spec["arm"] if seat==1 else "submitted-v6")
    write_gz(dest/"replay.json.gz",replay)
    write_gz(dest/"isolation.json.gz",events)
    audit_replay(replay,clock)
    moved=0
    sources=Counter()
    for i,color in enumerate(SIDES):
        file=dest/(color+".jsonl")
        rows=[json.loads(s) for s in file.read_bytes().splitlines()] if file.exists() else []
        moves=[f["move"] for f in replay["frames"][i+1::2]]
        assert len(moves)-1<=len(rows)<=len(moves)+int(replay.get("failedSide")==color)
        n=min(len(rows),len(moves))
        assert [r["move"] for r in rows[:n]]==moves[:n]
        for r in rows[:n]:
            if "iterations" in r:assert ("responseMovedUpdates" in r)==flags[i]
            if i==seat:
                sources[r["decisionSource"]]+=1
                moved+=int(r.get("responseMovedUpdates",0)>0)
        if file.exists():shared.compress(file)
    score={"1-0":float(seat==0),"0-1":float(seat==1),"1/2-1/2":.5}[replay["result"]]
    shared.save(dest/"score.json",dict(**spec,ok=True,points=score,failedSide=replay.get("failedSide"),
        reason=replay["reason"],plies=len(replay["frames"])-1,movedTurns=moved,sources=dict(sources)))

def summary(plan,rows):
    panels={}
    paired={}
    for arm in plan["arms"]:
        games=[r for r in rows if r["arm"]==arm]
        seeds=sorted({r["seed"] for r in games})
        assert len(games)==2*len(seeds)==len({(r["seed"],r["color"]) for r in games})
        paired[arm]=[sum(r["points"] for r in games if r["seed"]==s)/2 for s in seeds]
        panels[arm]=dict(points=sum(r["points"] for r in games),games=len(games),
            byColor={c:sum(r["points"] for r in games if r["color"]==c) for c in SIDES},
            wdl=[sum(r["points"]==s for r in games) for s in (1,.5,0)],
            forfeits=sum(bool(r["failedSide"]) for r in games),movedTurns=sum(r["movedTurns"] for r in games),
            scoreInterval=matrix.interval(paired[arm]))
    gain=matrix.interval([x-y for x,y in zip(paired["response"],paired["control"],strict=True)])
    cand=panels["response"]
    return dict(arms=panels,gain=gain,targetMet=cand["games"]==50 and cand["points"]>=37.5 and
                not any(v["forfeits"] for v in panels.values()))

def run(plan,path):
    if state()!=1:raise RuntimeError("THP-off launcher required")
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=pin:raise ValueError("Input changed: "+name)
    offline=read(ROOT/plan["offline"])
    assert offline["qualified"] and offline["model"]==shared.sha(ROOT/plan["model"])
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    binary=build(ROOT/plan["base"],out,read(ROOT/plan["model"])["private"])
    proof=certify(plan,out)
    with patch.dict(os.environ,{"FOW_PRIVATE_RESPONSE":"0"}):
        parity=contracts.check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"])
    shared.save(out/"qualification.json",dict(parity=parity,nativePrediction=proof,challenger=shared.sha(binary),
        opponent=shared.sha(ROOT/plan["reserveBrain"]),stockfish=shared.sha(ROOT/plan["stockfish"]),
        sources={f.name:shared.sha(f) for f in (out/"sources").iterdir() if f.is_file()}))
    hw=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes=hw["lanes"]
    shared.save(out/"allocation.json",hw)
    shared.bounded.LANES=lanes
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    def worker(spec,lane):
        dest=out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        receipt=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(dest)],dest/"worker",lane,timeout=3600)
        if receipt["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1400:])
        return read(dest/"score.json")
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(row),file=f)
    for stage in ("safety","match"):
        config=plan if stage=="match" else dict(plan,firstSeed=plan["safetySeed"],pairs=2)
        tasks=replication.fixtures(config)
        for t in tasks:t["stage"]=stage
        assert len(tasks)==len({t["id"] for t in tasks})==4*config["pairs"]
        random.Random(config["firstSeed"]).shuffle(tasks)
        shared.save(out/(stage+"-fixtures.json"),tasks)
        rows=shared.schedule(tasks,lanes,worker,publish)
        assert len(rows)==len(tasks)
        report=summary(plan,rows)
        shared.save(out/(stage+"-summary.json"),report)
        if any("startup" in r["reason"].lower() for r in rows): raise RuntimeError("Startup failure")
        if stage=="safety" and (any(r["failedSide"] for r in rows) or not report["arms"]["response"]["movedTurns"]):
            raise RuntimeError("Short-clock safety or activation failed")

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==3:game(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):run(plan,path)
