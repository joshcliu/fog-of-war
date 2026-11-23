"""Play the exact clock-grouped v7 filter only after its registered engineering checks."""
from pathlib import Path
import gzip
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_clock_groups.patch_engine import grouped
from benchmarks.v7_hidden_mobility import field
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_compiled_view import field as prior
HERE=Path(__file__).resolve().parent
raw_command=field.command

def build(source,out):
    src=out/"sources";shutil.copytree(source,src)
    path=src/"belief.cpp"
    text=grouped(path.read_text())
    text=replace(text,"    U overflow_seed=0,overflow_updates=0;","    U clock_grouped_updates=0,clock_grouped_extensions=0;\n    U overflow_seed=0,overflow_updates=0;")
    key="    pool.states.swap(committed);pool.started=true;pool.pending=false;pool.error.clear();return 0;\n}\nint filter_large_own_observation"
    text=replace(text,key,"    ++pool.clock_grouped_updates;\n    if(!sampled && committed.size()>pool.capacity)++pool.clock_grouped_extensions;\n"+key)
    path.write_text(text)
    path=src/"brain.cpp";key='                m.set("beliefSeconds",elapsed);'
    path.write_text(replace(path.read_text(),key,'''                if(clock_groups_enabled()){
                    m.set("clockGroupedUpdates",bot->belief.clock_grouped_updates);
                    m.set("clockGroupedExtensions",bot->belief.clock_grouped_extensions);
                }
'''+key))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)

def command(p,s,side,out,dest):
    cmd=raw_command(p,s,side,out,dest)
    if side==s["color"] and s["arm"]=="challenger":
        idx=cmd.index("FOGITOS_HIDDEN_MOBILITY=1");cmd[idx]="FOGITOS_CLOCK_GROUPS=1"
    return cmd

def play(p,dest,command_maker=command,counters=("clockGroupedUpdates","clockGroupedExtensions")):
    with patch.object(field,"command",command_maker):field.play(p,dest)
    row=field.read(dest/"audited.json")
    if row["arm"]=="challenger":
        side=row["color"]
        with gzip.open(dest/(side+".jsonl.gz"),"rt") as stream:ts=[json.loads(l) for l in stream]
        stats=row["seats"][side]
        for key in counters:
            stats[key]=max((t.get(key,0) for t in ts),default=0)
        field.save(dest/"audited.json",row)

def run(p,path,builder=build,activation="clockGroupedUpdates",lane_program=__file__):
    bank,jobs=field.bank,field.jobs
    assert bank.state()==1
    out=ROOT/p["output"]
    for name,h in (p["hashes"]|p["remoteHashes"]).items():assert field.sha(ROOT/name)==h,name
    out.mkdir(exist_ok=False)
    field.save(out/"protocol.json",p)
    with patch.object(field,"build",builder):receipt=field.install(p,out)
    field.save(out/"build.json",receipt)
    allocation=bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=bank.shared.bounded.LANES=allocation["lanes"]
    field.save(out/"allocation.json",allocation)
    def check(i):
        d=out/"isolation"/str(i);d.mkdir(parents=True)
        return bank.shared.bounded.run_logged([sys.executable,"-Bu",lane_program,path,"--lane",d],d/"worker",i,timeout=120)["returncode"]==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as workers:assert all(workers.map(check,range(len(lanes))))
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    for side in field.SIDES:
        d=out/"parity"/side;d.mkdir(parents=True)
        field.save(d/"result.json",jobs.probe(p,d,dict(stage="parity",white=side=="white",seed=p["probeSeed"])))
    for stage in ("safety","match"):
        with patch.object(jobs,"__file__",lane_program):
            rows=jobs.execute(p,path,stage,list(field.fixture(p,stage)),lanes)
        result=field.summarize(p,stage,rows)
        assert field.sha(out/"brain")==receipt["brain"]
        field.save(out/(stage+"-summary.json"),result)
        if stage=="safety" and (result["forfeits"] or not any(
                r["seats"].get(r["color"],{}).get(activation,0) for r in rows)):break
    field.save(out/"result.json",dict(stage=stage,summary=result))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();plan=field.read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(plan["id"]):run(plan,path)
    elif sys.argv[2]=="--lane":
        with patch.object(prior.isolated_bank_study,"ObservedStops",prior.PatientStops):
            prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:play(plan,Path(sys.argv[2]))
