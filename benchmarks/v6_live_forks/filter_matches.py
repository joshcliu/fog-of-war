"""Replicate full-size timings and exercise the opt-in filter in normal v6 games."""
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve.ablation import command as actor
from benchmarks.v5_deadline_reserve.contracts import run as deadline_contract
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_observation_filter import study as original
import referee


def command(p,role,seed,log,rounds=0,on=True):
    cmd=actor(p,role,seed,log,rounds)
    return ["/usr/bin/env","FOGITOS_PRIVATE_FILTER="+str(int(on)),*cmd] if role=="candidate" else cmd


def build(p,out):
    src=out/"sources";shutil.copytree((ROOT/p["reserveBrain"]).parent/"sources",src)
    belief=src/"belief.cpp";text=belief.read_text()
    enum="if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});"
    flag='static const bool prefilter_enabled=std::getenv("FOGITOS_PRIVATE_FILTER") && std::string(std::getenv("FOGITOS_PRIVATE_FILTER"))=="1";\n'
    text=replace(text,"int fb_observe(",flag+"static thread_local uint64_t skipped=0;\nint fb_observe(")
    guard=(original.HERE/"enemy_moves.inc").read_text().replace("if (enemy)", "if (enemy && prefilter_enabled)")
    belief.write_text(replace(text,enum,guard+" else "+enum))
    brain=src/"brain.cpp"
    brain.write_text(replace(brain.read_text(),'m.set("seq",seq);','m.flag("privateFilter",prefilter_enabled);m.set("prefilterSkippedTotal",skipped);m.set("seq",seq);'))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    return dict(binary=shared.sha(out/"brain"),source={f.name:shared.sha(f) for f in src.iterdir()})


def run(p,path):
    for name,h in (p["hashes"]|p["remoteHashes"]).items():assert shared.sha(ROOT/name)==h,name
    out=ROOT/p["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    diagnostic=ROOT/p["diagnostic"]
    assert json.loads((diagnostic/"summary.json").read_text())["passed"]
    original_plan=json.loads((diagnostic/"protocol.json").read_text())
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc);shared.bounded.LANES=alloc["lanes"]
    def repeat(c,lane):
        previous=diagnostic/c["id"]
        prior=json.loads((previous/"command.json").read_text())["command"]
        assert Path(prior[0]).name=="probe"
        cmd=[diagnostic/"probe",*prior[1:]];cmd[4]=str(1-c["orderIndex"])
        dest=out/"repeat"/c["id"]
        rc=shared.bounded.run_logged(cmd,dest,lane,input_text=(previous/"input.txt").read_text(),timeout=1800)
        assert not rc["returncode"]
        parse=lambda f:[line.split() for line in f.read_text().splitlines()]
        a=parse(previous/"stdout.txt");b=parse(dest/"stdout.txt")
        assert len(a)==len(b) and all(i[:6]+i[8:]==j[:6]+j[8:] for i,j in zip(a,b))
        enemy=[r for r in b if int(r[0])]
        return dict(ok=True,id=c["id"],panel=c["panel"],a=sum(float(r[6]) for r in enemy),b=sum(float(r[7]) for r in enemy))
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(row),file=f)
        print(row.get("id"),row.get("error",""),flush=True)
    allrows=shared.schedule(original_plan["cases"],alloc["lanes"],repeat,publish)
    assert len(allrows)==len(original_plan["cases"]) and all(r["ok"] for r in allrows)
    stats={}
    for panel in ("ordinary","expensive"):
        rs=[r for r in allrows if r["panel"]==panel]
        stats[panel]=dict(reduction=1-sum(r["b"] for r in rs)/sum(r["a"] for r in rs),
                          median=statistics.median(1-r["b"]/r["a"] for r in rs))
    shared.save(out/"repeat.json",stats)
    if stats["ordinary"]["reduction"]<-.05 or stats["expensive"]["reduction"]<=0 or stats["expensive"]["median"]<=0:
        shared.save(out/"summary.json",dict(status="independent timing repeat failed",timing=stats));return
    shared.save(out/"build.json",build(p,out));parity=[]
    for role,on in [("reserve",False),("candidate",False),("candidate",True)]:
        f=out/(role+str(on)+".jsonl")
        g=referee.run_match(command(p,role,p["safetySeed"],f,4,on),
             [sys.executable,str(ROOT/"vendor/mit-starter/baseline.py"),"--seed","483"],max_plies=12)
        rows=list(map(json.loads,f.read_text().splitlines()))
        assert not g.get("failedSide") and len(rows)>=3
        assert all(bool(r.get("privateFilter"))==on for r in rows)
        if on:assert rows[-1]["prefilterSkippedTotal"]>0
        parity.append([{k:r[k] for k in ("move","positions","iterations","expansions","rootWorlds","strategy")} for r in rows])
    assert parity[0]==parity[1]==parity[2]
    with patch.dict(os.environ,FOGITOS_PRIVATE_FILTER="1"):
        shared.save(out/"qualification.json",dict(parity=parity[0],deadline=deadline_contract(out/"brain",ROOT/p["stockfish"])))
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    def one(spec,lane):
        d=out/spec["stage"]/spec["id"];d.mkdir(parents=True);shared.save(d/"spec.json",spec)
        rc=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=2400)
        if rc["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1600:])
        return json.loads((d/"score.json").read_text())
    for stage,first,n in [("safety",p["safetySeed"],1),("match",p["firstSeed"],12)]:
        specs=[dict(id=f"{op}-{s}-{c}",opponent=op,seed=s,color=c,arm="candidate",stage=stage)
               for op in ("frozen","reserve") for s in range(first,first+n) for c in population.SIDES]
        random.Random(first).shuffle(specs)
        rows=shared.schedule(specs,alloc["lanes"],one,publish)
        assert len(rows)==len(specs) and all(r["ok"] for r in rows)
        if stage=="safety":assert all(not r["failedSide"] for r in rows)
    panels={op:shared.stats([r for r in rows if r["opponent"]==op]) for op in ("reserve","frozen")}
    shared.save(out/"summary.json",dict(status="screen complete",panels=panels,
        advance=all(v["points"]>=15 for v in panels.values()) and all(not r["failedSide"] for r in rows)))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=json.loads(path.read_text())
    if len(sys.argv)>2:
        d=Path(sys.argv[2])
        with patch.object(population,"command",command):population.play(p,d)
        spec=json.loads((d/"spec.json").read_text())
        with gzip.open(d/(spec["color"]+".jsonl.gz"),"rt") as f:
            rows=[r for r in map(json.loads,f) if r["decisionSource"]=="search"]
        assert all(r["privateFilter"] for r in rows)
    else:
        with compute_slot("v6 observation filter repeat and matched full games"):run(p,path)
