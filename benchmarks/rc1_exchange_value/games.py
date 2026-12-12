"""Qualify and play the preregistered exchange-value variant of Deadline + Reserve RC1."""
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
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.v5_deadline_reserve.ablation import command as actor
from benchmarks.v5_deadline_reserve.contracts import run as check_deadline
from benchmarks.v5_deadline_reserve.study import read

FLAG="FOGITOS_EXCHANGE_VALUE"
SIDES=population.SIDES

def command(plan,role,seed,log,rounds=0,enabled=True):
    args=actor(plan,role,seed,log,rounds)
    return ["/usr/bin/env",FLAG+"="+str(int(enabled)),*args] if role=="candidate" else args


def build(p,out):
    model=read(ROOT/p["model"])
    assert model["play"] and abs(model["equalRookExchangeCp"])>=1
    parent=(ROOT/p["reserveBrain"]).parent
    src=out/"sources";src.mkdir()
    for name,digest in read(parent/"build.json")["sources"].items():
        assert shared.sha(parent/"sources"/name)==digest
        shutil.copyfile(parent/"sources"/name,src/name)
    shutil.copyfile(HERE/"exchange.hpp",src/"exchange.hpp")
    (src/"exchange_parameters.hpp").write_text(
        f"constexpr double exchange_beta={model['beta']!r}, exchange_center={model['center']!r};\n")
    runtime=src/"runtime.hpp"
    code=replace(runtime.read_text(),'extern char** environ;', '#include "exchange.hpp"\nextern char** environ;')
    code=replace(code,'    uint64_t calls=0,castle_fallbacks=0;', '''    bool exchange_enabled=false;
    uint64_t exchange_changed=0,calls=0,castle_fallbacks=0;''')
    anchor='            if(fog_model)values[i]=fog_model->predict(children_[i],values[i]);'
    runtime.write_text(replace(code,anchor,anchor+'''
            if(exchange_enabled){
                const double previous=values[i];
                values[i]=exchange_value(children_[i],previous);
                exchange_changed+=std::abs(previous-values[i])>1e-12;
            }'''))
    brain=src/"brain.cpp";anchor='        bool empty=false;'
    code=replace(brain.read_text(),anchor,'''        const char* option=std::getenv("FOGITOS_EXCHANGE_VALUE");
        bool exchange=option && std::string(option)=="1";
        if(bot)for(auto& e:bot->evaluators)e->exchange_enabled=exchange;
'''+anchor)
    anchor='            m.set("seq",seq);'
    brain.write_text(replace(code,anchor,'''            if(exchange && bot){
                uint64_t changed=0;for(auto& e:bot->evaluators)changed+=e->exchange_changed;
                m.flag("exchangeValue",true);m.set("exchangeLeavesTotal",changed);
            }
'''+anchor))
    compiler=["c++","-std=c++17","-O3","-pthread"]
    subprocess.run([*compiler,brain,"-o",out/"brain"],check=True)
    subprocess.run([*compiler,"-I",src,HERE/"contracts.cpp","-o",out/"contracts"],check=True)
    checks=subprocess.check_output([out/"contracts"],text=True).strip()
    shared.save(out/"build.json",dict(binary=shared.sha(out/"brain"),model=shared.sha(ROOT/p["model"]),contracts=checks,
                sources={f.name:shared.sha(f) for f in src.iterdir()}))


def qualify(p,out):
    build(p,out);parity={}
    for role in ("reserve","candidate"):
        log=out/(role+"-off.jsonl")
        g=referee.run_match(command(p,role,p["safetySeed"],log,4,enabled=False),
            [sys.executable,str(ROOT/"vendor/mit-starter/baseline.py"),"--seed","483"],max_plies=10)
        assert not g.get("failedSide")
        rows=[json.loads(l) for l in log.read_text().splitlines()]
        assert len(rows)>=3 and all("exchangeValue" not in r for r in rows)
        parity[role]=[{k:r[k] for k in ("move","positions","strategy","rootWorlds","iterations","expansions")} for r in rows]
    assert parity["candidate"]==parity["reserve"]
    with patch.dict(os.environ,{FLAG:"1"}):
        deadline=check_deadline(out/"brain",ROOT/p["stockfish"])
    shared.save(out/"qualification.json",dict(parity=parity,deadline=deadline))


def play(p,d):
    with patch.object(population,"command",command):
        population.play(p,d)
    score=read(d/"score.json")
    work={}
    for side in SIDES:
        with gzip.open(d/(side+".jsonl.gz"),"rt") as f:
            traces=[r for r in map(json.loads,f) if r.get("decisionSource","search")=="search"]
        assert all(bool(r.get("exchangeValue"))==(side==score["color"]) for r in traces)
        totals=[r.get("exchangeLeavesTotal",0) for r in traces]
        assert all(a<=b for a,b in zip(totals,totals[1:]))
        work[side]=dict(search=len(traces),changedLeaves=max(totals,default=0),
                        iterations=sum(r["iterations"] for r in traces))
    shared.save(d/"game.json",dict(**score,work=work))


def main(path):
    p=read(path);out=ROOT/p["output"]
    if len(sys.argv)>2:
        play(p,Path(sys.argv[2]));return
    for name,h in (p["hashes"]|p["remoteHashes"]).items():assert shared.sha(ROOT/name)==h,name
    out.mkdir(exist_ok=False);shared.save(out/"protocol.json",p)
    qualify(p,out)
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc);shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()

    def work(s,lane):
        d=out/s["stage"]/s["id"];d.mkdir(parents=True,exist_ok=False);shared.save(d/"spec.json",s)
        run=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=2400)
        if run["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1200:])
        return read(d/"game.json")
    def receipt(r):
        with (out/"completed.jsonl").open("a") as f:print(json.dumps(r),file=f)
        print(r.get("id"),r.get("points"),r.get("error",""),flush=True)

    for stage in ("safety","match"):
        first,count=(p["safetySeed"],1) if stage=="safety" else (p["firstSeed"],12)
        specs=[dict(stage=stage,id=f"{op}-{s}-{side}",seed=s,color=side,arm="candidate",opponent=op)
               for op in ("reserve","frozen") for s in range(first,first+count) for side in SIDES]
        random.Random(first).shuffle(specs)
        rows=shared.schedule(specs,alloc["lanes"],work,receipt)
        assert len(rows)==len(specs) and all(r["ok"] for r in rows)
        if stage=="safety":
            assert all(not r["failedSide"] for r in rows)
            assert sum(r["work"][r["color"]]["changedLeaves"] for r in rows)>0
    panels={op:shared.stats([r for r in rows if r["opponent"]==op]) for op in ("reserve","frozen")}
    advance=all(v["closed"]==24 and v["points"]>=15 and v["forfeits"]==0 for v in panels.values())
    shared.save(out/"summary.json",dict(panels=panels,advance=advance))


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
