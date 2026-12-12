"""Evaluate time saved by doing pure child construction during a verified nonempty update."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from statistics import median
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
from benchmarks.v6_carried_overlap.study import CHECKS,clustered_interval
from benchmarks.v6_filter_witness.build import HERE as WITNESS
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_streamed_search.study import packets,peak_kib,Worker,wire
from benchmarks.v6_witness_geometry.build import build,HERE

FIELDS=(*CHECKS,"uciReceipt")
MEASURES=("measuredSeconds","beliefSeconds","constructionSeconds","overlappedSeconds","geometryReady","geometryUsed",
          "geometryChildren","geometryCapped","geometryError","carryLaunched")


def replay(plan,i):
    case=plan["cases"][i];seed,data=packets(case)
    out=ROOT/plan["output"]/f"case-{i}"
    out.mkdir()
    save(out/"input.json",dict(case=case,seed=seed,cpus=sorted(os.sched_getaffinity(0)),privateSha256=
        hashlib.sha256(json.dumps([(a,v,b) for a,v,b,_ in data]).encode()).hexdigest()))
    panels=[(24,0),(24,1),(0,1),(0,0)]
    if i%2:panels.reverse()
    if i%4>=2:panels=panels[2:]+panels[:2]
    for rounds,enabled in panels:
        os.environ.update(FOW_WITNESS_GEOMETRY=str(enabled),FOW_CARRY_AUDIT="1",FOW_CARRY_TURNS=str(case["turn"]))
        worker=Worker(SimpleNamespace(brain=out.parent/"brain",engine=ROOT/plan["stockfish"],
                      seed=seed,rounds=rounds),"candidate",case["side"][0])
        rows=[]
        try:
            for seq,(own,views,bank,legal) in enumerate(data,1):
                end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
                worker.send(wire(seq,own,"-",bank,end,views));r=worker.read(end+5)
                if not r or r["seq"]!=seq:raise ValueError("missing worker reply")
                rows.append(dict(seq=seq,legal=r["choice"] in legal,bank=bank,
                                 **{k:r.get(k) for k in (*FIELDS,*MEASURES)}))
            save(out/f"r{rounds}-a{enabled}.json",dict(rows=rows,peakKiB=peak_kib(worker.proc.pid)))
        finally:worker.close()


def grade(plan,out):
    panels={}
    for rounds in (24,0):
        results=[]
        for i,c in enumerate(plan["cases"]):
            arms=[json.loads((out/f"case-{i}"/f"r{rounds}-a{a}.json").read_bytes()) for a in (0,1)]
            a,b=[x["rows"][-1] for x in arms]
            assert a["bank"]==b["bank"] and not any(r["carryLaunched"] for r in arms[0]["rows"])
            assert not any(r["carryLaunched"] for r in arms[1]["rows"][:-1])
            results.append(dict(i=i,seedFamily=c["folder"],type=c["group"],late=c["priorIneligible"],
                legal=all(r["legal"] and not r["geometryError"] for x in arms for r in x["rows"]),
                peakMiB=max(x["peakKiB"] for x in arms)/1024,ready=b["geometryReady"],used=b["geometryUsed"],
                children=b["geometryChildren"],memoryCap=b["geometryCapped"],
                different=[k for k in FIELDS if a[k]!=b[k]],serial=a["measuredSeconds"],enabled=b["measuredSeconds"],
                timeSavedFraction=1-b["measuredSeconds"]/a["measuredSeconds"],
                constructSaved=a["constructionSeconds"]-b["constructionSeconds"],
                filterExtra=b["beliefSeconds"]-a["beliefSeconds"]))
        strata={}
        for group in ("slow","ordinary"):
            rr=[r for r in results if r["type"]==group]
            strata[group]=dict(n=len(rr),saving=median(r["timeSavedFraction"] for r in rr),paired95=clustered_interval(rr),
                medianSecondsSaved=median(r["serial"]-r["enabled"] for r in rr),
                active=sum(r["used"]>0 for r in rr),lateActive=sum(r["late"] and r["used"]>0 for r in rr),
                medianChildren=median(r["children"] for r in rr))
        panels[str(rounds)]=dict(strata=strata,rows=results)
    rows=[r for p in panels.values() for r in p["rows"]]
    gates=dict(complete=len(rows)==24,valid=all(r["legal"] and r["peakMiB"]<=4096 for r in rows),
        parity=all(not r["different"] for r in panels["24"]["rows"]),
        activation=panels["0"]["strata"]["slow"]["lateActive"]>=3,
        slowSpeed=all(p["strata"]["slow"]["saving"]>=.03 for p in panels.values()),
        ordinary=all(p["strata"]["ordinary"]["saving"]>=-.05 for p in panels.values()))
    return dict(criteria=gates,qualified=all(gates.values()),panels=panels)


def main(plan,proto):
    if state()!=1:raise RuntimeError("THP must be disabled")
    for f,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/f)!=pin:raise ValueError(f)
    if not json.loads((ROOT/plan["witnessSummary"]).read_bytes())["qualifies"]:raise ValueError("witness gate")
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);(out/"protocol.json").write_bytes(proto.read_bytes())
    exe=build(ROOT/plan["base"],out)
    save(out/"build.json",dict(sha256=sha(exe),sources={p.name:sha(p) for p in (out/"sources").iterdir()}))
    for folder in (HERE,WITNESS):
        contract=out/(folder.name+"-contract")
        subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",out/"sources",folder/"contract.cpp","-o",contract],check=True)
        log=subprocess.run([contract],capture_output=True,text=True,check=True)
        (out/(folder.name+"-contract.txt")).write_text(log.stdout)
    os.environ.update(FOW_WITNESS_GEOMETRY="0",FOW_CARRY_AUDIT="0")
    save(out/"parity.json",check_parity(exe,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    alloc=hardware(plan["resources"],len(plan["cases"]));lanes=alloc["lanes"];save(out/"allocation.json",alloc)
    def one(i):
        with (out/f"worker-{i}.log").open("x") as log:
            return subprocess.run(["taskset","-c",",".join(map(str,lanes[i%len(lanes)])),sys.executable,"-Bu",
                __file__,proto,str(i)],stdout=log,stderr=subprocess.STDOUT).returncode
    codes=[]
    for first in range(0,len(plan["cases"]),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:
            codes.extend(pool.map(one,range(first,min(first+len(lanes),len(plan["cases"])))))
    save(out/"completion.json",dict(codes=codes))
    if any(codes):raise RuntimeError(codes)
    gate=grade(plan,out);save(out/"gate.json",gate)
    if gate["qualified"]:
        code=(ROOT/"benchmarks/v6_streamed_search/matches.py").read_text()
        code=replace(code,"FOW_STREAMED_SEARCH=","FOW_WITNESS_GEOMETRY=")
        code=replace(code,'r.get("rootHits",0)','r.get("geometryUsed",0)').replace('"stream"','"geometry"')
        path=out/"games.py";path.write_text(code)
        spec=importlib.util.spec_from_file_location("witness_games",path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.run_matches(plan,proto,1)


if __name__=="__main__":
    proto=Path(sys.argv[1]).resolve();plan=json.loads(proto.read_bytes())
    if len(sys.argv)>2:replay(plan,int(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):main(plan,proto)

