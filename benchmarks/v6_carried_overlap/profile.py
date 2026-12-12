"""Profile ordinary v6 root construction on wall-clock and fixed-work search trees."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.v6_live_forks.controller import replace
from benchmarks.paper_clock.study import save,sha
from benchmarks.v6_streamed_search.study import packets,Worker,wire


def build(base,out):
    src=out/"sources"
    shutil.copytree(base,src)
    p=src/"search.hpp";s=p.read_text()
    s=replace(s,"    void construct(const Pool& belief,Hist history) {","""    double harvest_seconds=0.,registry_seconds=0.,root_eval_seconds=0.,gadget_seconds=0.;
    void construct(const Pool& belief,Hist history) {""")
    s=replace(s,"        auto next=harvest(","        const auto start_harvest=now();\n        auto next=harvest(")
    s=replace(s,'        phase="sample";','        harvest_seconds=now()-start_harvest;\n        phase="sample";')
    s=replace(s,"        for(auto& r:roots)reg(r.node);","""        const auto start_registry=now();
        for(auto& r:roots)reg(r.node);
        registry_seconds=now()-start_registry;""")
    s=replace(s,'        phase="root-evaluation";','        const auto start_eval=now();\n        phase="root-evaluation";')
    s=replace(s,'        phase="gadget";','        root_eval_seconds=now()-start_eval;\n        const auto start_gadget=now();\n        phase="gadget";')
    s=replace(s,"        selector=std::make_shared<Info>(Identity{!me,generation}","        gadget_seconds=now()-start_gadget;\n        selector=std::make_shared<Info>(Identity{!me,generation}")
    s=replace(s,'        m.set("constructionSeconds",constructed-start);','''        m.set("harvestSeconds",harvest_seconds);m.set("registrySeconds",registry_seconds);
        m.set("scoreRootsSeconds",root_eval_seconds);m.set("groupSeconds",gadget_seconds);
        m.set("constructionSeconds",constructed-start);''')
    p.write_text(s)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)


def worker(plan,i):
    case=plan["cases"][i]
    seed,stream=packets(case)
    out=ROOT/plan["output"]
    modes=[0,24] if i%2 else [24,0]
    for rounds in modes:
        process=Worker(SimpleNamespace(brain=out/"brain",engine=ROOT/plan["stockfish"],rounds=rounds,seed=seed),"candidate",case["side"][0])
        try:
            for seq,(actual,views,bank,legal) in enumerate(stream,1):
                started=time.monotonic()
                deadline=started+max(.01,bank-min(2.,bank*.25))
                process.send(wire(seq,actual,"-",bank,deadline,views))
                row=process.read(started+210)
                if not row or row["seq"]!=seq:raise ValueError("missing profile decision")
                if row["choice"]!="-" and row["choice"] not in legal:raise ValueError("illegal profile decision")
            save(out/f"case-{i}-{rounds}.json",dict(case=case,rounds=rounds,bank=bank,row=row))
        finally:process.close()


def main(plan,protocol):
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False);shutil.copyfile(protocol,out/"protocol.json")
    for p,h in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/p)!=h:raise ValueError(p)
    build(ROOT/plan["base"],out)
    save(out/"build.json",dict(sha256=sha(out/"brain"),sources={p.name:sha(p) for p in (out/"sources").iterdir()}))
    allocation=hardware(plan["resources"],len(plan["cases"]))
    save(out/"allocation.json",allocation);lanes=allocation["lanes"]
    def one(i):
        with (out/f"worker-{i}.log").open("x") as log:
            return subprocess.run(["taskset","-c",",".join(map(str,lanes[i%len(lanes)])),sys.executable,"-Bu",__file__,protocol,str(i)],stdout=log,stderr=subprocess.STDOUT).returncode
    statuses=[]
    for start in range(0,len(plan["cases"]),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:statuses.extend(pool.map(one,range(start,min(len(plan["cases"]),start+len(lanes)))))
    save(out/"completion.json",dict(statuses=statuses))
    if any(statuses):raise RuntimeError(statuses)


if __name__=="__main__":
    p=Path(sys.argv[1]).resolve();plan=json.loads(p.read_bytes())
    if len(sys.argv)>2:worker(plan,int(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):main(plan,p)

