"""Measure which root weights predict the player's next private view on live timed trees."""
from collections import Counter
from contextlib import contextmanager
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import select
import shutil
import signal
from statistics import mean
import subprocess
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.rc1_reply_posterior.integration import replace

HERE=Path(__file__).resolve().parent
NAMES=("gadget","prior","uniformRoots","uniformBelief","blend")


def read(path):
    return json.loads(path.read_bytes())


def read_replay(path):
    with gzip.open(path,"rt") as f:return json.load(f)


def order(*parts):
    return hashlib.sha256("/".join(map(str,parts)).encode()).hexdigest()


def choose(plan):
    rows=[]
    for panel in plan["panels"]:
        options=[]
        for d in (ROOT/"results"/panel/"match").glob("reserve-*"):
            rec=read(d/"receipt.json")
            sides=[i for i,c in enumerate(rec["commands"]) if any(arg.endswith("/"+plan["parentBrain"]) for arg in c)]
            assert len(sides)==1
            seat=sides[0];side=("white","black")[seat];cmd=rec["commands"][seat]
            spec=read(d/"spec.json")
            seed=int(cmd[cmd.index("--seed")+1])
            turns=[]
            with gzip.open(d/(side+".jsonl.gz"),"rt") as f:
                for turn,line in enumerate(f,1):
                    t=json.loads(line)
                    if turn>20 or t.get("decisionSource")!="search" or t.get("overflowUpdates") or t.get("positions",0)>65536:break
                    if turn>=6:turns.append(turn)
            slots=[]
            for a,b in ((6,10),(11,15),(16,20)):
                eligible=[t for t in turns if a<=t<=b]
                if eligible:slots.append(min(eligible,key=lambda t:order(plan["id"],d.name,t)))
            if slots:
                options.append(dict(game=d.name,dir=str(d.relative_to(ROOT)),panel=panel,side=side,seat=seat,seed=seed,family=spec["seed"],turns=slots))
        used=set();counts=Counter()
        for case in sorted(options,key=lambda r:order(plan["id"],panel,r["game"])):
            if case["family"] in used or counts[case["side"]]==8:continue
            used.add(case["family"]);counts[case["side"]]+=1
            rows.append(case)
        assert len(used)==16 and set(counts.values())=={8}
    assert len({r["family"] for r in rows})==len(rows)
    return rows


def build(out,plan):
    with ZipFile(ROOT/plan["package"]) as z:
        for f in z.namelist():
            if f.startswith("native/"):z.extract(f,out)
    src=out/"native";path=src/"brain.cpp"
    shutil.copyfile(HERE/"forecast.hpp",src/"forecast.hpp")
    code=replace(path.read_text(),"using namespace obscuro;",'#include "forecast.hpp"\nusing namespace obscuro;')
    code=replace(code,'            const bool prefix=forced!="-",','''            std::string audit_move;
            if(forced.rfind("forecast=",0)==0) { audit_move=forced.substr(9);forced="-"; }
            const bool prefix=forced!="-",''')
    code=replace(code,'            m.set("seq",seq);','''            if(!audit_move.empty() && bot && choice!="-" && !bot->belief.overflow_updates && bot->belief.states.size()<=65536) {
                m.text("forecastAction",audit_move);
                m.fields["forecast"]=forecast_json(*bot->search,bot->belief,parse_move(audit_move));
            }
            m.set("seq",seq);''')
    path.write_text(code)
    subprocess.run(["c++","-std=c++17","-pthread","-O3",path,"-o",out/"brain"],check=True)
    shared.save(out/"build.json",dict(native=shared.sha(path),observer=shared.sha(src/"forecast.hpp"),
                binary=shared.sha(out/"brain"),package=shared.sha(ROOT/plan["package"])))


@contextmanager
def process(out,case,plan,d):
    with (d/"native.stderr").open("wb") as f:
        p=subprocess.Popen([out/"brain","candidate",case["side"][0],str(case["seed"]),ROOT/plan["engine"],"0"],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=f,start_new_session=True,bufsize=0)
        try:
            if not select.select([p.stdout],[],[],10)[0] or p.stdout.readline()!=b"READY\n":raise RuntimeError("startup failed")
            yield p
        finally:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait();p.stdout.close();p.stdin.close()


def predict(d,plan):
    case=read(d/"case.json");out=ROOT/plan["output"]
    # The worker receives the historic player's observations and committed own actions only.
    # Results for the final selected turn precede any access to its post-move observation.
    with process(out,case,plan,d) as p:
        forecasts=[];prefix=[]
        for request in read(d/"private-packets.json"):
            i=request["turn"]
            bank=request["bank"];deadline=time.monotonic()+bank-min(2.,bank*.25)
            tag="forecast="+request["action"] if "action" in request else "-"
            packet=wire(i,request["previous"],tag,bank,deadline,request["views"])
            p.stdin.write(packet)
            if not select.select([p.stdout],[],[],max(0.,deadline-time.monotonic()))[0]:
                raise RuntimeError("worker exceeded own clock")
            raw=p.stdout.readline()
            if not raw:raise RuntimeError("native exited")
            r=json.loads(raw);assert r["seq"]==i
            prefix.append({k:r.get(k) for k in ("choice","positions","rootWorlds","overflowUpdates","iterations")})
            if i in case["turns"] and "forecast" in r:
                f=r["forecast"];assert r["forecastAction"]==request["action"]
                assert all(len(view)==64 and len(probs)==4 and min(probs)>=0 for view,probs in f.items())
                assert all(abs(sum(row[k] for row in f.values())-1.)<1e-7 for k in range(4))
                forecasts.append(dict(turn=i,action=request["action"],native=r["choice"],p=f))
    shared.save(d/"sealed.json",dict(case=case,prefix=prefix,forecasts=forecasts))


def release_packets(case,d):
    game=read_replay(ROOT/case["dir"]/"replay.json.gz");frames=game["frames"]
    seat=case["seat"];side=case["side"];packets=[]
    for turn in range(1,max(case["turns"])+1):
        ply=2*(turn-1)+seat
        request=dict(turn=turn,bank=frames[ply]["clocks"][seat],previous="-" if turn==1 else frames[ply-1]["move"],
                     views=[frames[j][side] for j in range(0 if turn==1 else ply-1,ply+1)])
        if turn in case["turns"]:request["action"]=frames[ply+1]["move"]
        packets.append(request)
    shared.save(d/"private-packets.json",packets)


def score(out,plan,cases):
    labels={};per_panel={};diffs=[];n=0
    for case in cases:
        d=out/case["panel"]/case["game"]
        sealed=read(d/"sealed.json")
        assert sealed["case"]==case
        frames=read_replay(ROOT/case["dir"]/"replay.json.gz")["frames"]
        observed=[]
        for item in sealed["forecasts"]:
            ply=2*(item["turn"]-1)+case["seat"]
            assert item["action"]==frames[ply+1]["move"]
            truth=frames[ply+1][case["side"]]
            f={k:vals+[(vals[0]+vals[1])/2] for k,vals in item["p"].items()}
            assert truth in f and f[truth][3]>0
            brier=[sum((v[k]-(key==truth))**2 for key,v in f.items()) for k in range(5)]
            observed.append(dict(turn=item["turn"],native=item["native"],action=item["action"],observed=truth,probability=f[truth],brier=brier))
        n+=len(observed)
        labels[d.name+"/"+case["panel"]]=dict(panel=case["panel"],family=case["family"],forecasts=observed,
                                             hash=shared.sha(d/"sealed.json"),replay=shared.sha(ROOT/case["dir"]/"replay.json.gz"))
    for panel in plan["panels"]:
        group=[v for v in labels.values() if v["panel"]==panel and v["forecasts"]]
        values=[[mean(r["brier"][k] for r in g["forecasts"]) for k in range(5)] for g in group]
        ds=[v[0]-v[4] for v in values]
        per_panel[panel]=dict(cases=len(group),events=sum(len(v["forecasts"]) for v in group),brier=dict(zip(NAMES,map(mean,zip(*values)))),gain=mean(ds))
        diffs.extend(ds)
    rng=random.Random(916197);boot=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
    gate=(len(diffs)>=36 and n>=85 and mean(diffs)>=.01 and boot[249]>0 and sum(p["gain"]>0 for p in per_panel.values())>=2)
    shared.save(out/"labels.json",labels)
    result=dict(panels=per_panel,used=len(diffs),decisions=n,planned=sum(len(c["turns"]) for c in cases),gain=mean(diffs),
                paired95=[boot[249],boot[9749]],advance=gate)
    shared.save(out/"summary.json",result);print(json.dumps(result),flush=True)


def main(path):
    p=read(path);out=ROOT/p["output"]
    if len(sys.argv)>2:
        predict(Path(sys.argv[2]),p);return
    for name,digest in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==digest,name
    out.mkdir(exist_ok=False);shared.save(out/"protocol.json",p)
    build(out,p)
    cases=choose(p)
    assert cases==read(ROOT/p["roster"])
    shared.save(out/"selection.json",cases)
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"]);shared.save(out/"allocation.json",alloc)
    shared.bounded.LANES=alloc["lanes"]
    for c in cases:
        d=out/c["panel"]/c["game"];d.mkdir(parents=True)
        shared.save(d/"case.json",c);release_packets(c,d)
    def work(c,lane):
        d=out/c["panel"]/c["game"]
        execution=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=240)
        if execution["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1000:])
        return dict(ok=True,id=c["panel"]+"/"+c["game"],hash=shared.sha(d/"sealed.json"))
    def receipt(r):
        with (out/"receipts.jsonl").open("a") as f:print(json.dumps(r),file=f)
    done=shared.schedule(cases,alloc["lanes"],work,receipt)
    assert len(done)==48 and all(r.get("ok") for r in done)
    score(out,p,cases)

if __name__=="__main__":main(Path(sys.argv[1]).resolve())
