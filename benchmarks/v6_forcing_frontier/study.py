"""Replay the frozen private search and compare verified leaves and tactical extensions in full games."""
import gzip
import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.misty_thp.launch import state
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_forcing_frontier.build import build
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_streamed_search import matches
from benchmarks.v6_streamed_search.study import packets,Worker,wire

HERE=Path(__file__).parent
def read(path):
    return json.loads(path.read_bytes())

def validate(plan, out):
    fens={}
    def add(board):
        end=referee.outcome(board,Counter())
        check=board.is_attacked_by(not board.turn,board.king(board.turn))
        loses=("0-1","1-0")[not board.turn]
        def loses_now(move):
            after=board.copy(stack=False);after.push(move)
            result=referee.outcome(after,Counter())
            return bool(result and result==(loses,"King capturable"))
        fens[board.fen(en_passant="fen")]=bool(not end and check and all(loses_now(m) for m in referee.fow_moves(board)))
    cases=read(HERE/"cases.json")
    for c in cases:
        frames=json.load(gzip.open(ROOT/c["folder"]/"replay.json.gz","rt"))["frames"];b=referee.FowBoard()
        for i,frame in enumerate(frames):
            if i:b.push_uci(frame["move"])
            if i%5==0:add(b)
            if i==2*(c["turn"]-1)+int(c["side"]=="black"):
                x=b.copy(stack=False);x.push_uci(c["action"]);x.push_uci(c["reply"])
                add(x)
    for fen in ("4r1k1/8/8/8/8/8/8/4K2R w K - 0 1","4r1k1/8/8/8/8/8/8/4K2R w K - 100 1"):
        add(referee.FowBoard(fen))
    got=subprocess.run([out/"contract"],input="\n".join(fens)+"\n",text=True,capture_output=True,check=True)
    vals=[bool(int(x)) for x in got.stdout.splitlines()]
    assert len(vals)==len(fens) and vals==list(fens.values()) and any(vals) and not all(vals)
    return dict(positions=len(vals),forced=sum(vals),examples=fens)

def replay(plan,i):
    case=read(HERE/"cases.json")[i];out=ROOT/plan["output"]
    seed,stream=packets(case)
    os.environ.update(FOW_FORCING_FRONTIER="off",FOW_PROOF_AUDIT="1")
    bot=Worker(SimpleNamespace(brain=out/"brain",engine=ROOT/plan["stockfish"],rounds=0,seed=seed),"candidate",case["side"][0])
    try:
        for seq,(actual,views,bank,legal) in enumerate(stream,1):
            end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
            bot.send(wire(seq,actual,"-",bank,end,views))
            row=bot.read(max(end+30,time.monotonic()+180))
            if not row or row["seq"]!=seq:raise RuntimeError("missing replay response")
            if row["choice"]!="-" and row["choice"] not in legal:raise ValueError("illegal response")
        result=dict(case=case,receipt=row)
        if row["choice"]!="-":
            bot.send(f"PROOF {seq} {case['action']} {case['reply']}\n".encode())
            audit=bot.read(time.monotonic()+180)
            assert audit and audit["full"]["total"]==row["positions"] and audit["paths"]["total"]==row["rootWorlds"]
            for k in ("full","paths","distinct","reach"):
                m=audit[k]
                assert -1e-7<=m["policyMass"]<=m["expandedForcing"]+1e-7 and m["expandedForcing"]<=m["forcing"]+1e-7 and m["forcing"]<=m["available"]+1e-7 and m["available"]<=m["total"]+1e-7
            result["audit"]=audit
        shared.save(out/f"private-{i:02}.json",result)
    finally:bot.close()

def play(plan,dest):
    spec=read(dest/"spec.json")
    def decision(p,role,seed,log):
        arm=spec["arm"] if role=="candidate" else "control"
        return ["env","FOW_FORCING_FRONTIER="+arm,*command(p,role,seed,log)]
    with patch.object(matches,"command",decision):
        matches.play(plan,dest)
    score=read(dest/"score.json");trace=dest/(spec["color"]+".jsonl.gz")
    with gzip.open(dest/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
    nmoves=len(frames[1+int(spec["color"]=="black")::2])
    rows=list(map(json.loads,gzip.open(trace,"rt")))[:nmoves] if trace.exists() else []
    searched=[r for r in rows if r["decisionSource"]=="search"];keys=("verifiedLeaves","correctedLeaves","frontierScans","frontierExpanded","iterations","expansions","replySeconds")
    metrics={k:sum(r[k] for r in searched) for k in keys}
    if spec["arm"]=="control":assert metrics["verifiedLeaves"]==0
    if spec["arm"]!="frontier":assert metrics["frontierScans"]==0
    score.update(metrics=metrics,loggedSearch=len(searched),missing=nmoves-len(rows));shared.save(dest/"score.json",score)

def games(plan,path,out):
    allocation=shared.hardware(plan["resources"],50);shared.save(out/"allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    def worker(spec,lane):
        dest=out/spec["stage"]/spec["id"];dest.mkdir(parents=True)
        shared.save(dest/"spec.json",spec)
        done=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"play",dest],dest/"worker",lane,timeout=3600)
        if done["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True,row=read(dest/"score.json"))
    arms=["control","leaf","frontier"]
    for stage,count,first in (("safety",4,plan["safetySeed"]),("match",25,plan["firstSeed"])):
        roster=fixtures(dict(plan,pairs=count,firstSeed=first,arms=arms))
        for s in roster:s.update(workers=0,stage=stage)
        random.Random(first).shuffle(roster);shared.save(out/(stage+"-fixtures.json"),roster)
        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as f:print(json.dumps(row),file=f)
        results=shared.schedule(roster,lanes,worker,publish)
        assert len(results)==len(roster) and all(r["ok"] for r in results)
        rows=[r["row"] for r in results];scores={};paired={}
        for arm in arms:
            group=[r for r in rows if r["arm"]==arm]
            assert {(r["seed"],r["color"]) for r in group}=={(s,c) for s in range(first,first+count) for c in ("white","black")}
            paired[arm]=[sum(r["points"] for r in group if r["seed"]==s)/2 for s in range(first,first+count)]
            totals=Counter()
            for r in group:totals.update(r["metrics"])
            scores[arm]=dict(points=sum(r["points"] for r in group),wdl=[sum(r["points"]==s for r in group) for s in (1,.5,0)],
                             forfeits=sum(bool(r["forfeit"]) for r in group),score=interval(paired[arm]),metrics=dict(totals))
        for arm in arms:scores[arm]["delta"]=interval([x-y for x,y in zip(paired[arm],paired["control"],strict=True)])
        shared.save(out/(stage+"-summary.json"),scores)
        if stage=="safety":
            if scores["control"]["forfeits"]:return
            arms=[a for a in arms if not scores[a]["forfeits"] and (a=="control" or scores[a]["metrics"]["correctedLeaves"] or scores[a]["metrics"]["frontierExpanded"])]
            if len(arms)==1:return

def run(plan,path):
    assert state()==1
    for k,h in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/k)!=h:raise ValueError(k)
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    binary=build(ROOT/plan["base"],out)
    shared.save(out/"build.json",dict(binary=shared.sha(binary),sources={p.name:shared.sha(p) for p in (out/"sources").iterdir()}))
    shared.save(out/"referee-contract.json",validate(plan,out));os.environ["FOW_FORCING_FRONTIER"]="control"
    shared.save(out/"parity.json",check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    count=len(read(HERE/"cases.json"));lanes=shared.hardware(plan["resources"],count)["lanes"]
    def case(i):
        with (out/f"probe-{i}.log").open("x") as log:
            lane=",".join(map(str,lanes[i%len(lanes)]))
            subprocess.run(["taskset","-c",lane,sys.executable,"-Bu",__file__,path,"probe",str(i)],stdout=log,stderr=subprocess.STDOUT,check=True)
    for start in range(0,count,len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:list(pool.map(case,range(start,min(start+len(lanes),count))))
    games(plan,path,out)
    assert shared.sha(binary)==read(out/"build.json")["binary"]

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();plan=read(path)
    if len(sys.argv)==2:
        with compute_slot(plan["id"]):run(plan,path)
    elif sys.argv[2]=="probe":replay(plan,int(sys.argv[3]))
    elif sys.argv[2]=="play":play(plan,Path(sys.argv[3]))
