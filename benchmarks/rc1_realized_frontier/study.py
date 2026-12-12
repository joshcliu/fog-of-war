"""Follow the completed ordinary policy through the tree used for a timed Fogitos move."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import median
from zipfile import ZipFile
import gzip
import json
import os
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.rc1_defense_hazard.elite_replay import receive,worker
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.paper_clock.study import save,sha

HERE=Path(__file__).resolve().parent


def selection(plan):
    selected=[]
    for panel in plan["panels"]:
        options=[]
        for directory in (ROOT/"results"/panel/"match").glob("*-reserve"):
            spec=json.loads((directory/"spec.json").read_text())
            seat=spec["color"]
            receipt=json.loads((directory/"receipt.json").read_text())
            args=receipt["commands"][int(seat=="black")]
            seed=int(args[args.index("--seed")+1])
            logfile=directory/(seat+".jsonl.gz")
            with gzip.open(logfile,"rt") as f:
                for turn,line in enumerate(f,1):
                    r=json.loads(line)
                    if turn>13 or r.get("decisionSource")!="search" or r.get("overflowUpdates") or r.get("positions",0)>65536:
                        break
                    if turn<6:continue
                    key=sha256(f"{plan['id']}/{directory.name}/{turn}".encode()).hexdigest()
                    options.append((key,dict(panel=panel,dir=str(directory.relative_to(ROOT)),seed=seed,family=spec["seed"],side=seat,turn=turn)))
        used=set()
        for _,r in sorted(options):
            if r["family"] in used:continue
            used.add(r["family"]);selected.append(r)
            if len(used)==8:break
        assert len(used)==8
    return selected


def measure(case,plan,out):
    directory=ROOT/case["dir"];side=case["side"];seat=int(side=="black")
    with gzip.open(directory/"replay.json.gz","rt") as f:game=json.load(f)
    frames=game["frames"];settings=plan["resources"];trace=[]
    result=dict(case)
    try:
        with (out/(directory.name+".stderr")).open("wb") as stderr, worker(out/"brain","candidate",side,case["seed"],stderr) as proc:
            end=time.monotonic()+settings["caseTimeoutSeconds"]
            for turn in range(1,case["turn"]+1):
                ply=(turn-1)*2+seat;bank=frames[ply]["clocks"][seat]
                hard=time.monotonic()+bank-min(2.,.25*bank)
                tag="profile" if turn==case["turn"] else "-"
                packet=wire(turn,"-" if turn==1 else frames[ply-1]["move"],tag,bank,hard,
                            [frames[j][side] for j in range(0 if turn==1 else ply-1,ply+1)])
                proc.stdin.write(packet)
                reply=receive(proc,min(hard,end),settings["memoryMiBPerNative"])
                assert reply["seq"]==turn
                if reply["choice"]=="-":raise RuntimeError("native did not complete a searched move")
                trace.append({k:reply[k] for k in ("choice","positions","rootWorlds","iterations","expansions")})
            measured=reply["horizon"]
            board=referee.FowBoard()
            for frame in frames[1:ply+1]:board.push_uci(frame["move"])
            assert set(measured)=={m.uci() for m in referee.fow_moves(board)}
            assert all(len(d)==7 and min(d)>=0 and abs(sum(d)-1)<1e-8 for dd in measured.values() for d in dd)
            result.update(chosen=reply["choice"],coverage=measured,trace=trace,game=sha(directory/"replay.json.gz"))
    except (RuntimeError,TimeoutError,BrokenPipeError) as e:
        result.update(censored=str(e),trace=trace)
    save(out/(directory.name+".json"),result)
    return result


def main(protocol):
    p=json.loads(protocol.read_text());out=ROOT/"results"/p["id"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    cases=selection(p);save(out/"selection.json",cases)
    assert sha(ROOT/p["package"])==p["packageSha256"]
    with ZipFile(ROOT/p["package"]) as z:
        for f in z.namelist():
            if f.startswith("native/"):z.extract(f,out)
    src=out/"native"
    shutil.copyfile(HERE/"profile.hpp",src/"profile.hpp")
    path=src/"brain.cpp"
    code=replace(path.read_text(),"using namespace obscuro;",'#include "profile.hpp"\nusing namespace obscuro;')
    code=replace(code,'            const bool prefix=forced!="-",', '''            const bool profile=forced=="profile";
            if(profile)forced="-";
            const bool prefix=forced!="-",''')
    code=replace(code,'            m.set("seq",seq);','''            if(profile && choice!="-" && bot) m.fields["horizon"]=horizon_json(*bot->search);
            m.set("seq",seq);''')
    path.write_text(code)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",path,"-o",out/"brain"],check=True)
    save(out/"build.json",dict(package=p["packageSha256"],instrumented=sha(path),probe=sha(HERE/"profile.hpp"),
                               binary=sha(out/"brain"),script=sha(Path(__file__)),engine=sha(ROOT/"reference/assets/stockfish14")))
    with ThreadPoolExecutor(max_workers=p["resources"]["workers"]) as pool:
        rows=list(pool.map(lambda c:measure(c,p,out),cases))
    scored=[r for r in rows if "coverage" in r]
    high=Counter(r["panel"] for r in scored if min(d[0] for d in r["coverage"][r["chosen"]])>=.2)
    def summarize(rows,k):
        distributions=[r["coverage"][r["chosen"]][k] for r in rows]
        return {name:median(d[i] for d in distributions) for i,name in enumerate(
            ("static1","static2","static3","terminal1","terminal2","terminal3","expanded3"))} if rows else {}
    report=dict(selected=len(rows),scored=len(scored),censored=[r for r in rows if "coverage" not in r],high=high,
                medians={name:summarize(scored,k) for k,name in enumerate(("gadget","prior"))},
                qualifies=sum(high.values())>=6 and all(high[panel]>=2 for panel in p["panels"]))
    save(out/"summary.json",report);print(json.dumps(report))


if __name__=="__main__":main(Path(sys.argv[1]).resolve())
