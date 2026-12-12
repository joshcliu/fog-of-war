"""Sketch5 decision-only test. No labels, referee boards or elite choices reach the worker."""
import json
from pathlib import Path
import select
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_view_forecast.study import process,read
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.rc1_reply_posterior.integration import replace

def build(p,out):
    with ZipFile(ROOT/p["package"]) as z:
        for f in z.namelist():
            if f.startswith("native/"):z.extract(f,out)
    src=out/"native";shutil.copy2(Path(__file__).with_name("capture.hpp"),src/"capture.hpp");cpp=src/"brain.cpp"
    code=replace(cpp.read_text(),"using namespace obscuro;",'#include "capture.hpp"\nusing namespace obscuro;')
    code=replace(code,'            const bool prefix=forced!="-",','''            const bool assess=forced=="capture-audit";
            if(assess)forced="-";
            const bool prefix=forced!="-",''')
    code=replace(code,'            m.set("seq",seq);','''            if(assess && bot && choice!="-" && !bot->belief.states.empty()) {
                double audit_start=now();
                RNG audit_rng(opt.seed ^ (uint64_t(seq)*0x9e3779b97f4a7c15ULL));
                m.set("sample",std::min<size_t>(96,bot->belief.states.size()));
                m.fields["captureMenu"]=secured_menu(bot->belief,audit_rng);
                m.set("auditSeconds",now()-audit_start);
            }
            m.set("seq",seq);''')
    cpp.write_text(code)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",cpp,"-o",out/"brain"],check=True)
    shared.save(out/"build.json",dict(worker=shared.sha(out/"brain"),cpp=shared.sha(cpp),observer=shared.sha(src/"capture.hpp"),package=shared.sha(ROOT/p["package"])))

def run_case(p,d):
    c=read(d/"case.json");records=[];last=len(c["packets"]);start=time.monotonic()
    with process(ROOT/p["output"],c,p,d) as brain:
        for req in c["packets"]:
            seq=req["turn"];bank=req["bank"];deadline=time.monotonic()+bank-min(2,bank/4)
            brain.stdin.write(wire(seq,req["previous"],"capture-audit" if seq==last else "-",bank,deadline,req["views"]))
            end=min(deadline,start+180)
            if not select.select([brain.stdout],[],[],max(0,end-time.monotonic()))[0]:
                shared.save(d/"result.json",dict(censored="worker time budget",prefix=records));return
            line=brain.stdout.readline()
            if not line:raise RuntimeError("native process exited")
            ans=json.loads(line);assert ans["seq"]==seq
            records.append({k:ans.get(k) for k in ("seq","positions","choice","rootWorlds","iterations","overflowUpdates")})
    if "captureMenu" not in ans:
        shared.save(d/"result.json",dict(censored="no final native search",prefix=records));return
    native=ans["choice"];menu=ans["captureMenu"];n=ans["sample"]
    assert sorted(menu)==sorted(c["menu"]) and n>0
    minimum=lambda k:menu[k][1]*8>=7*n and menu[k][2]==0
    eligible=[k for k in menu if minimum(k)]
    preferred=min(eligible,key=lambda k:(-menu[k][1],-menu[k][0],k)) if eligible else native
    chosen=native if native in eligible else preferred
    shared.save(d/"result.json",dict(prefix=records,native=native,sample=n,menu=menu,seconds=ans["auditSeconds"],chosen=chosen,changed=chosen!=native))

def main(path):
    p=read(path);out=ROOT/p["output"]
    if len(sys.argv)>2:run_case(p,Path(sys.argv[2]));return
    for f,d in (p["hashes"]|p["remoteHashes"]).items():assert shared.sha(ROOT/f)==d,f
    out.mkdir(exist_ok=False);shared.save(out/"protocol.json",p);build(p,out)
    cases=read(ROOT/p["packets"]);allocation=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",allocation);shared.bounded.LANES=allocation["lanes"]
    def one(c,lane):
        d=out/"decisions"/c["id"];d.mkdir(parents=True);shared.save(d/"case.json",c)
        exe=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=220)
        if exe["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1600:])
        r=read(d/"result.json");return dict(id=c["id"],ok=True,hash=shared.sha(d/"result.json"),censored=r.get("censored"),changed=r.get("changed",False))
    def receipt(r):
        with (out/"receipts.jsonl").open("a") as f:print(json.dumps(r),file=f,flush=True)
    rows=shared.schedule(cases,allocation["lanes"],one,receipt)
    assert len(rows)==len(cases) and all(r["ok"] for r in rows)
    shared.save(out/"sealed.json",dict(cases=len(rows),censored=sum(bool(r["censored"]) for r in rows),changed=sum(r["changed"] for r in rows),receipts=shared.sha(out/"receipts.jsonl")))
if __name__=="__main__":main(Path(sys.argv[1]).resolve())
