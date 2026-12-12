"""Private-history stress test followed by an admitted equal-clock match."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_blocked_walks.build import build
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_streamed_search import matches
from benchmarks.v6_streamed_search.study import packets,Worker,wire

PREFIX_FIELDS=("positions","choice","rootWorlds","strategy","iterations","expansions")
def read(path):
    return json.loads(path.read_bytes())

def probe(plan,i):
    out=ROOT/plan["output"];case=plan["cases"][i];turn=case["turn"]
    folder=out/f"case-{i:02}";folder.mkdir()
    seed,stream=packets(case)
    order=("measure","redirect") if i%4 in (0,3) else ("redirect","measure")
    args=SimpleNamespace(brain=out/"brain",engine=ROOT/plan["stockfish"],rounds=0,seed=seed)
    for mode in order:
        with patch.dict(os.environ,{"FOW_BLOCKED_WALKS":mode,"FOW_WALK_TARGET":str(turn)}):
            bot=Worker(args,"candidate",case["side"][0])
        prefix=[]
        try:
            for seq,(actual,views,bank,legal) in enumerate(stream,1):
                end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
                bot.send(wire(seq,actual,"-",bank,end,views))
                row=bot.read(end+30)
                if not row or row["seq"]!=seq:raise RuntimeError("missing current response")
                if row["choice"]=="-":break
                if row["choice"] not in legal:raise RuntimeError("illegal response")
                if seq<turn:prefix.append([row[k] for k in PREFIX_FIELDS])
        finally:bot.close()
        digest=hashlib.sha256(json.dumps(prefix,sort_keys=True).encode()).hexdigest()
        shared.save(folder/(mode+".json"),dict(seq=seq,prefix=digest,activeCPUs=sorted(os.sched_getaffinity(0)),row=row))

def grade(plan,out):
    comparisons=[]
    for i,case in enumerate(plan["cases"]):
        folder=out/f"case-{i:02}"
        m,r=(read(folder/(s+".json")) for s in ("measure","redirect"))
        base,new=m["row"],r["row"];turn=case["turn"]
        available=m["seq"]==r["seq"]==turn and all(row["choice"]!="-" for row in (base,new))
        # Full referee boards are opened for grading only. The worker receives its private views.
        game=json.load(gzip.open(ROOT/case["folder"]/"replay.json.gz","rt"))
        ply=2*(turn-1)+int(case["side"]=="black")
        board=referee.FowBoard()
        for f in game["frames"][1:ply+1]:board.push_uci(f["move"])
        safe=0
        for move in referee.fow_moves(board):
            after=board.copy(stack=False);after.push(move)
            safe+=after.king(after.turn) is None or not after.is_attacked_by(after.turn,after.king(not after.turn))
        row=dict(case=i,turn=turn,stress=case["stress"],survivingMoves=safe,available=available,
                 prefixAgrees=m["prefix"]==r["prefix"],original=game["frames"][ply+1]["move"])
        if available:
            for receipt in (base,new):
                parts=sum(receipt[k] for k in ("walkPublished","walkFresh","walkTerminal","walkBusy","walkRace"))
                assert parts==receipt["walkAttempts"] and receipt["walkRedirected"]<=receipt["walkOffers"]
            row.update(sameBelief=base["positions"]==new["positions"],positions=base["positions"],
                       base=base["choice"],new=new["choice"],redirects=new["walkRedirected"],
                       iterationRatio=new["iterations"]/max(1,base["iterations"]),
                       baseWalks=base["walkAttempts"],basePublished=base["walkPublished"],
                       baseFresh=base["walkFresh"],baseTerminal=base["walkTerminal"],baseBusy=base["walkBusy"],
                       baseRace=base["walkRace"],newPublished=new["walkPublished"]+new["walkRedirected"])
        comparisons.append(row)
    stress=[r for r in comparisons if r["stress"] and r["available"]]
    useful=sum(r["survivingMoves"]>=2 and r["redirects"]>0 for r in stress)
    ratio=median(r["iterationRatio"] for r in stress) if stress else 0
    integrity=all(r["prefixAgrees"] and r["available"] and r["sameBelief"] for r in comparisons)
    return dict(qualified=integrity and useful>=3 and ratio>=.80,integrity=integrity,
                usefulStress=useful,medianIterationsRatio=ratio,rows=comparisons)

def play(plan,dest):
    spec=read(dest/"spec.json")
    def dispatch(p,role,seed,log):
        arm="redirect" if role=="candidate" and spec["arm"]=="redirect" else "off"
        return ["env","FOW_BLOCKED_WALKS="+arm,*command(p,role,seed,log)]
    with patch.object(matches,"command",dispatch):
        matches.play(plan,dest)
    score=read(dest/"score.json")
    trace=dest/(spec["color"]+".jsonl.gz")
    rows=[]
    if trace.exists():
        with gzip.open(trace,"rt") as f:
            rows=[r for r in map(json.loads,f) if r["decisionSource"]=="search"]
    score["candidateTracePresent"]=trace.exists()
    metrics={k:sum(r.get(k,0) for r in rows) for k in ("walkAttempts","walkPublished","walkRedirected","walkFresh","walkBusy","walkTerminal","walkRace")}
    assert spec["arm"]=="redirect" or not metrics["walkAttempts"]
    score["walks"]=metrics;shared.save(dest/"score.json",score)

def games(plan,path,out):
    allocation=shared.hardware(plan["resources"],50)
    shared.save(out/"match-allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    def worker(spec,lane):
        dest=out/spec["stage"]/spec["id"];dest.mkdir(parents=True)
        shared.save(dest/"spec.json",spec)
        done=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"play",dest],dest/"worker",lane,timeout=3600)
        if done["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True,row=read(dest/"score.json"))
    for stage,count,first in (("safety",4,plan["safetySeed"]),("match",25,plan["firstSeed"])):
        roster=fixtures(dict(plan,pairs=count,firstSeed=first,arms=["control","redirect"]))
        for spec in roster:spec.update(workers=0,stage=stage)
        random.Random(first).shuffle(roster);shared.save(out/(stage+"-fixtures.json"),roster)
        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as f:print(json.dumps(row),file=f)
        results=shared.schedule(roster,lanes,worker,publish)
        assert len(results)==len(roster) and all(r["ok"] for r in results)
        rows=[r["row"] for r in results];scores={};paired={}
        for arm in ("control","redirect"):
            group=[r for r in rows if r["arm"]==arm]
            paired[arm]=[sum(r["points"] for r in group if r["seed"]==s)/2 for s in range(first,first+count)]
            scores[arm]=dict(points=sum(r["points"] for r in group),wdl=[sum(r["points"]==s for r in group) for s in (1,.5,0)],
                             forfeits=sum(bool(r["forfeit"]) for r in group),score=interval(paired[arm]),
                             redirected=sum(r["walks"]["walkRedirected"] for r in group))
        scores["difference"]=interval([x-y for x,y in zip(paired["redirect"],paired["control"])])
        shared.save(out/(stage+"-summary.json"),scores)
        if stage=="safety" and (any(r["forfeit"] for r in rows) or not scores["redirect"]["redirected"]):return

def run(plan,path):
    assert state()==1
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=pin:raise ValueError(name)
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    binary=build(ROOT/plan["base"],out)
    shared.save(out/"build.json",dict(binary=shared.sha(binary),sources={f.name:shared.sha(f) for f in (out/"sources").iterdir()}))
    os.environ["FOW_BLOCKED_WALKS"]="off"
    shared.save(out/"parity.json",check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    allocation=shared.hardware(plan["resources"],len(plan["cases"]))
    shared.save(out/"replay-allocation.json",allocation);lanes=allocation["lanes"]
    def case(i):
        with (out/f"probe-{i}.log").open("x") as log:
            lane=",".join(map(str,lanes[i%len(lanes)]))
            return subprocess.run(["taskset","-c",lane,sys.executable,"-Bu",__file__,path,"probe",str(i)],
                                  stdout=log,stderr=subprocess.STDOUT).returncode
    for first in range(0,len(plan["cases"]),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:
            codes=list(pool.map(case,range(first,min(first+len(lanes),len(plan["cases"])))))
        if any(codes):raise RuntimeError(codes)
    summary=grade(plan,out);shared.save(out/"gate.json",summary)
    if summary["qualified"]:games(plan,path,out)
    assert shared.sha(binary)==read(out/"build.json")["binary"]

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();plan=read(path)
    if len(sys.argv)==2:
        with compute_slot(plan["id"]):run(plan,path)
    elif sys.argv[2]=="probe":probe(plan,int(sys.argv[3]))
    elif sys.argv[2]=="play":play(plan,Path(sys.argv[3]))
