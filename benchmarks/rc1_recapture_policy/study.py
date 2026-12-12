"""Run frozen timed search on private prefixes, sealing same-square reply forecasts."""
from pathlib import Path
import json, select, shutil, subprocess, sys, time
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as tools
from benchmarks.rc1_view_forecast.study import process, read
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.v5_deadline_reserve.player import wire

def build(out,plan):
    with ZipFile(ROOT/plan["package"]) as archive:
        for f in archive.namelist():
            if f.startswith("native/"): archive.extract(f,out)
    src=out/"native"
    shutil.copyfile(Path(__file__).with_name("readout.hpp"),src/"readout.hpp")
    cpp=src/"brain.cpp"
    code=replace(cpp.read_text(),"using namespace obscuro;",'#include "readout.hpp"\nusing namespace obscuro;')
    code=replace(code,'            const bool prefix=forced!="-",','''            std::string probe;
            if(forced.rfind("assess=",0)==0){probe=forced.substr(7);forced="-";}
            const bool prefix=forced!="-",''')
    cpp.write_text(replace(code,'            m.set("seq",seq);','''            if(!probe.empty() && bot && choice!="-" && !bot->belief.overflow_updates) {
                m.fields["captureForecast"]=recapture_report(*bot->search,bot->belief,parse_move(probe));
            }
            m.set("seq",seq);'''))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",cpp,"-o",out/"brain"],check=True)
    tools.save(out/"build.json",dict(binary=tools.sha(out/"brain"),sources={f.name:tools.sha(f) for f in src.iterdir()}))

def predict(plan,d):
    c=read(d/"case.json");out=ROOT/plan["output"];rows=[];counts=[]
    with process(out,c,plan,d) as brain:
        for q in c["turns"]:
            seq=q["turn"];bank=q["bank"];deadline=time.monotonic()+bank-min(2.,bank/4)
            tag="assess="+q["action"] if "action" in q else "-"
            brain.stdin.write(wire(seq,q["previous"],tag,bank,deadline,q["views"]))
            if not select.select([brain.stdout],[],[],max(0.,deadline-time.monotonic()))[0]:
                raise TimeoutError("private query exceeded deadline")
            response=json.loads(brain.stdout.readline())
            assert response["seq"]==seq and response["positions"]==q["count"] and not response["overflowUpdates"]
            counts.append(response["positions"])
            if "action" in q:
                record=response.get("captureForecast")
                rows.append(dict(turn=seq,action=q["action"],chosen=response["choice"],forecast=record))
    tools.save(d/"sealed.json",dict(id=c["id"],counts=counts,rows=rows))

def main(path):
    plan=read(path);out=ROOT/plan["output"]
    if len(sys.argv)>2:
        predict(plan,Path(sys.argv[2]));return
    for name,digest in (plan["hashes"]|plan["remoteHashes"]).items(): assert tools.sha(ROOT/name)==digest,name
    out.mkdir(exist_ok=False);tools.save(out/"protocol.json",plan);build(out,plan)
    cases=read(ROOT/plan["packets"]);assert len({c["id"] for c in cases})==len(cases)
    allocation=tools.hardware(plan["resources"],32);tools.save(out/"allocation.json",allocation)
    tools.bounded.LANES=allocation["lanes"]
    def one(c,lane):
        d=out/"decisions"/c["id"];d.mkdir(parents=True);tools.save(d/"case.json",c)
        run=tools.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=240)
        if run["returncode"]: raise RuntimeError((d/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True,id=c["id"],hash=tools.sha(d/"sealed.json"))
    def log(r):
        with (out/"receipts.jsonl").open("a") as f: print(json.dumps(r),file=f)
    done=tools.schedule(cases,allocation["lanes"],one,log)
    assert len(done)==len(cases) and all(r["ok"] for r in done)
    tools.save(out/"sealed.json",dict(games=len(done),receipts=tools.sha(out/"receipts.jsonl")))

if __name__=="__main__": main(Path(sys.argv[1]).resolve())
