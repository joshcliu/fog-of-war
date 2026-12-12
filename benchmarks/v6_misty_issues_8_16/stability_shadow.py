"""Observe early recommendations, then actually finish the same unshortened search."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_streamed_search.study import packets,Worker,wire
from benchmarks.v6_misty_issues_8_16.build import build

def main():
    plan=json.loads((ROOT/"benchmarks/plans/sketch5-v6-misty-issues-8-16-2026-11-21-v1.json").read_bytes())
    out=ROOT/"results/local-v6-misty-8-stability-shadow-2026-11-21-v1"
    out.mkdir(exist_ok=False)
    archived=ROOT/"results/sketch5-v6-sibling-scores-matches-2026-11-21-v1/match"
    cases=[];seeds=set()
    for score_path in sorted(archived.glob("control-*/score.json")):
        spec=json.loads(score_path.read_bytes())
        side="black" if spec["color"]=="white" else "white"
        if spec["seed"] in seeds or sum(c["side"]==side for c in cases)>=2:continue
        rows=list(map(json.loads,gzip.open(score_path.parent/(side+".jsonl.gz"),"rt")))
        if len(rows)<8 or any(r["decisionSource"]!="search" for r in rows[:8]):continue
        cases.append(dict(folder=str(score_path.parent.relative_to(ROOT)),side=side,turn=8))
        seeds.add(spec["seed"])
        if len(cases)==4:break
    assert len(cases)==4
    engine=ROOT/"reference/assets/stockfish14"
    save(out/"manifest.json",dict(cases=cases,engine=sha(engine),role="shadow; finish every full timed search"))
    _,_=build(ROOT/plan["base"],out)
    search=out/"sources/search.hpp"
    code=replace(search.read_text(),"stopped_early=true;released=std::max(0.,loop_end-now());break;",
                    "stopped_early=true;released=std::max(0.,loop_end-now());")
    code=replace(code,'m.flag("stabilityStop",', '''if(stopped_early){
            m.text("earlyLeader",uci(actual->actions.at(gauge.previous_leader)));
            auto late=std::max_element(actual->rm.strategy.begin(),actual->rm.strategy.end());
            m.text("lateLeader",uci(actual->actions.at(late-actual->rm.strategy.begin())));
        }
        m.flag("stabilityStop",''')
    search.write_text(code)
    shadow=out/"shadow"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",out/"sources/brain.cpp","-o",shadow],check=True)
    save(out/"build.json",dict(binary=sha(shadow),source=sha(search)))
    rows=[]
    for i,case in enumerate(cases):
        seed,stream=packets(case)
        args=SimpleNamespace(brain=shadow,seed=seed,engine=engine,rounds=0)
        with patch.dict(os.environ,{"FOW_MISTY_ISSUE":"stable"}):
            actor=Worker(args,"candidate",case["side"][0])
        try:
            for seq,(own,view,bank,legal) in enumerate(stream,1):
                end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
                actor.send(wire(seq,own,"-",bank,end,view))
                row=actor.read(end+15)
                assert row and row["choice"] in legal and row["seq"]==seq
                rows.append(dict(case=i,turn=seq,**row))
        finally:actor.close()
    stopped=[r for r in rows if r["stabilityStop"]]
    save(out/"summary.json",dict(decisions=len(rows),eligible=len(stopped),
         changes=sum(r["lateLeader"]!=r["earlyLeader"] for r in stopped),
         playedDifferent=sum(r["choice"]!=r["earlyLeader"] for r in stopped),rows=rows))

if __name__=="__main__":
    with compute_slot("v6-stability-shadow"):main()
