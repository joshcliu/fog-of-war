"""Measure full-pool, sample and carried support before conditional strength testing."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock.study import save,sha
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_streamed_search.study import packets,Worker,wire,referee
from benchmarks.v6_threat_refresh.build import build


def replay(plan,i):
    case=plan["cases"][i]
    out=ROOT/plan["output"]/f"case-{i:02}"
    out.mkdir()
    seed,stream=packets(dict(case,turn=max(case["turns"])))
    os.environ.update(FOW_THREAT_REFRESH="2",FOW_SUPPORT_AUDIT="1",
                      FOW_REFRESH_TURNS=" ".join(map(str,case["turns"])))
    args=SimpleNamespace(brain=out.parent/"brain",engine=ROOT/plan["stockfish"],rounds=0,seed=seed)
    actor=Worker(args,"candidate",case["side"][0])
    history=[(a,v,b) for a,v,b,_ in stream]
    save(out/"input.json",dict(case=case,cpus=sorted(os.sched_getaffinity(0)),
         privateHash=hashlib.sha256(json.dumps(history).encode()).hexdigest()))
    try:
        for seq,(own,views,bank,legal) in enumerate(stream,1):
            end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
            actor.send(wire(seq,own,"-",bank,end,views))
            # Recorded actions remain authoritative even if a reconstruction misses its budget.
            row=actor.read(max(end+30,time.monotonic()+300))
            if not row or row["seq"]!=seq:raise RuntimeError(f"missing reply {seq}")
            if row["choice"]!="-" and row["choice"] not in legal:raise ValueError("illegal reconstructed move")
            if seq in case["turns"]:
                item=dict(row=row,available=row["choice"]!="-")
                if item["available"]:
                    actor.send(f"LABSUPPORT {seq}\n".encode())
                    probe=actor.read(time.monotonic()+180)
                    if not probe or probe["full"]!=row["positions"] or probe["path"]!=row["rootWorlds"]:
                        raise RuntimeError("invalid audit")
                    if set(probe["actions"])!=legal:raise RuntimeError("private menu")
                    if any(not (0<=r[k]<=probe[k]+1e-7) for r in probe["actions"].values()
                           for k in ("full","sample","path","distinct","reachMass")):raise ValueError("invalid mass")
                    item["audit"]=probe
                save(out/f"turn-{seq}.json",item)
    finally:actor.close()


def grade(plan,out):
    report=[]
    for i,case in enumerate(plan["cases"]):
        folder=ROOT/case["folder"]
        game=json.load(gzip.open(folder/"replay.json.gz","rt"))
        trace={r["decision"]:r for r in map(json.loads,gzip.open(folder/(case["side"]+".jsonl.gz"),"rt"))}
        for seq in case["turns"]:
            sealed=json.loads((out/f"case-{i:02}"/f"turn-{seq}.json").read_bytes())
            orig=trace[seq];row=sealed["row"];side=case["side"]=="white"
            label="development" if i==0 else "loss" if seq==max(case["turns"]) else "control"
            r=dict(index=i,seq=seq,group=label,original=orig["move"],originalPositions=orig["positions"],
                   originalPaths=orig["rootWorlds"],available=sealed["available"],proposed=row["choice"])
            report.append(r)
            if not r["available"]:continue
            probe=sealed["audit"]
            same=probe["full"]==orig["positions"]
            move=orig["move"];a=probe["actions"][move]
            b=row.get("refreshSafer","")
            # Decode the replay only after all actors sealed their private estimates.
            board=referee.FowBoard()
            ply=2*(seq-1)+int(not side)
            for frame in game["frames"][1:ply+1]: board.push_uci(frame["move"])
            def exposure(action):
                after=board.copy(stack=False);after.push_uci(action)
                return after.king(not side) is not None and after.is_attacked_by(not side,after.king(side))
            risk={k:a[k]/probe[k] if probe[k] else None for k in ("full","sample","path","distinct","reachMass")}
            threat=row.get("refreshTrigger",False) and row.get("refreshExposed")==move
            fullgap=pathgap=0.
            if b:
                alt=probe["actions"][b]
                fullgap=risk["full"]-alt["full"]/probe["full"]
                pathgap=risk["path"]-alt["path"]/probe["path"]
            r.update(sameEndpointCount=same,paths=probe["path"],distinct=probe["distinct"],risk=risk,
                     actualExposure=exposure(move),trigger=row.get("refreshTrigger",False),actionTrigger=threat,
                     alternative=b,confirmed=bool(same and threat and fullgap>=.04 and fullgap-pathgap>=.06
                     and exposure(move) and not exposure(b)),sampled=row.get("refreshSample",0))
            if label=="development":
                r["b8EnemyRook"]=probe["opponentRooks"].get("57",dict(full=0,path=0,sample=0,reachMass=0))
                r["totals"]={k:probe[k] for k in ("full","sample","path","distinct","reachMass")}
                r["menu"]=probe["actions"]
    pairs={}
    for r in report:
        if r["group"]!="development":pairs.setdefault(r["index"],{})[r["group"]]=r
    valid=[v for v in pairs.values() if all(v.get(label,{}).get("sameEndpointCount") for label in ("loss","control"))]
    confirmed=sum(v["loss"]["confirmed"] for v in valid); false=sum(v["control"]["actionTrigger"] for v in valid)
    gates=dict(development=report[0].get("sameEndpointCount",False),usablePairs=len(valid)>=10,
               rescuedThreatCoverage=confirmed>=3,controls=len(valid)>0 and false*3<=len(valid))
    return dict(criteria=gates,qualified=all(gates.values()),pairs=len(valid),confirmed=confirmed,
                controlTriggers=false,records=report)


def run(plan,path):
    if state()!=1:raise RuntimeError("THP should be off")
    for file,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/file)!=pin:raise ValueError(file)
    out=ROOT/plan["output"];out.mkdir(exist_ok=False)
    (out/"protocol.json").write_bytes(path.read_bytes())
    exe=build(ROOT/plan["base"],out)
    save(out/"build.json",dict(sha256=sha(exe),sources={p.name:sha(p) for p in (out/"sources").iterdir()}))
    os.environ["FOW_THREAT_REFRESH"]="0"
    save(out/"parity.json",check_parity(exe,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    alloc=hardware(plan["resources"],len(plan["cases"]));save(out/"allocation.json",alloc);lanes=alloc["lanes"]
    def one(i):
        with (out/f"worker-{i}.log").open("x") as log:
            return subprocess.run(["taskset","-c",",".join(map(str,lanes[i%len(lanes)])),sys.executable,
                 "-Bu",__file__,path,str(i)],stdout=log,stderr=subprocess.STDOUT).returncode
    codes=[]
    for first in range(0,len(plan["cases"]),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:
            codes.extend(pool.map(one,range(first,min(first+len(lanes),len(plan["cases"])))))
    save(out/"completion.json",dict(codes=codes))
    if any(codes):raise RuntimeError(codes)
    gate=grade(plan,out);save(out/"summary.json",gate)
    if gate["qualified"]:
        code=(ROOT/"benchmarks/v6_streamed_search/matches.py").read_text()
        code=replace(code,"FOW_STREAMED_SEARCH=","FOW_THREAT_REFRESH=")
        code=replace(code,'r.get("rootHits",0)','r.get("refreshAdded",0)').replace('"stream"','"refresh"')
        script=out/"games.py";script.write_text(code)
        spec=importlib.util.spec_from_file_location("threat_matches",script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.run_matches(plan,path,1)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();plan=json.loads(path.read_bytes())
    if len(sys.argv)>2:replay(plan,int(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):run(plan,path)
