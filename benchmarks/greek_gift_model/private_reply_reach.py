"""Measure the realized reply's support and search depth on reconstructed private histories."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import shutil
from statistics import mean, median
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model import private_expansion_transfer as transfer
from benchmarks.greek_gift_model.private_reply_contract import proposals
from benchmarks.public_policy.private_stream import Stream
from benchmarks.v5_deadline_reserve.player import Worker,wire
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent
PROTOCOL=HERE/"private_reply_reach_protocol.json"
PLAN=json.loads(PROTOCOL.read_bytes())
PARENT=ROOT/PLAN["parent"]
OUT=ROOT/"results"/PLAN["id"]
ENGINE=ROOT/"reference/assets/stockfish14"
FROZEN=ROOT/"results/local-v7-prepared-replies-2026-11-22-v1/pristine"
MODES=("off","capture","learned")
PARITY=("choice","positions","rootWorlds","iterations","expansions","strategy")


def read(path):
    return json.loads(path.read_bytes())


def save(path,data):
    with path.open("x") as f:
        json.dump(data,f,sort_keys=True,allow_nan=False)
        f.write("\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build():
    src=OUT/"sources"
    shutil.copytree(PARENT/"sources",src)
    pins=read(PARENT/"build.json")["files"]
    for f in src.iterdir():
        assert digest(f)==pins["sources/"+f.name],f
    search=src/"search.hpp"
    s=replace(search.read_text(),"    bool king_sampling=false;","    const int probe_ply=std::stoi(std::getenv(\"FOGITOS_PROBE_PLY\"));\n    bool king_sampling=false;")
    s=replace(s,"bool guide=reply_order!=", "bool guide=threat_root_ply==probe_ply && reply_order!=")
    s=replace(s,'        m.fields["strategy"]=strategy.json();return', (HERE/"private_reply_reach.inc").read_text()+'\n        m.fields["strategy"]=strategy.json();return')
    search.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",OUT/"probe"],check=True)
    save(OUT/"build.json",dict(instrumented=digest(OUT/"probe"),frozen=digest(FROZEN),
         search=digest(search),inc=digest(HERE/"private_reply_reach.inc"),runner=digest(Path(__file__)),
         parent=digest(PARENT/"build.json"),plan=digest(PROTOCOL),engine=digest(ENGINE)))


def register():
    groups=defaultdict(list)
    for panel,team,side,gid,path,pin in transfer.roster():
        groups[panel,side].append((gid,team,path,pin))
    cases=[]
    for (panel,responder),items in sorted(groups.items()):
        items.sort(key=lambda i:sha256(("private-reply-reach-v1/"+i[0]).encode()).digest())
        for turn,(gid,team,path,pin) in zip((5,8,11),items[:3],strict=True):
            h=digest(path)
            assert pin is None or h==pin
            focal="black" if responder=="white" else "white"
            cases.append(dict(panel=panel,team=team,id=gid,focal=focal,responder=responder,turn=turn,
                ply=2*(turn-1)+int(focal=="black"),seed=2831572001+len(cases),path=str(path.relative_to(ROOT)),sha256=h))
    assert len(cases)==len({c["id"] for c in cases})==30
    for side in ("white","black"):
        next(c for c in cases if c["focal"]==side)["parity"]=True
    return cases


def frames(case):
    path=ROOT/case["path"]
    raw=path.read_bytes()
    assert sha256(raw).hexdigest()==case["sha256"]
    return json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)["frames"]


def private_input(case):
    fs=frames(case)
    stop,side=case["ply"],case["focal"]
    if len(fs)<=stop+2:
        return None
    seat=int(side=="black")
    return [dict(views=[r[side] for r in fs[max(0,p-1):p+1]],bank=fs[p]["clocks"][seat],
                 own=fs[p+1]["move"]) for p in range(seat,stop+1,2)]


def search(case,steps,mode,binary):
    settings=read(PARENT/"protocol.json")
    env=dict(FOGITOS_REPLY_EXPANSION=mode,FOGITOS_PROBE_PLY=str(case["ply"]),FOGITOS_PROBE_ACTION=steps[-1]["own"],
             FOW_STREAMED_SEARCH="0",FOW_TACTICAL32="tactical",FOW_PRIOR_MODEL=str(ROOT/settings["frozenExperiment"]/"model"),
             FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=sys.executable,
             OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
    args=SimpleNamespace(brain=str(binary),engine=str(ENGINE),rounds=24,seed=case["seed"])
    prefix=[]
    side=case["focal"]
    stream=Stream(side)
    with patch.dict(os.environ,env),closing(Worker(args,"candidate",side[0])) as bot:
        prev="-"
        for turn,step in enumerate(steps,1):
            for view in step["views"]:
                obs=stream.observe(view,step["bank"])
            assert step["own"] in obs["legal"]
            end=time.monotonic()+75
            bot.send(wire(turn,prev,"-",step["bank"],end,step["views"]))
            reply=bot.read(end+1)
            if reply is None:
                raise TimeoutError(f"native timeout at {turn}")
            assert reply["seq"]==turn
            prefix.append({k:reply.get(k) for k in PARITY})
            prev=step["own"]
            stream.record(prev)
    return prefix,reply


def run_case(case):
    steps=private_input(case)
    if steps is None:
        return dict(id=case["id"],status="game ended before reply")
    out=OUT/"exports"/(case["id"]+".json")
    arms={}
    previous=None
    for mode in MODES:
        history,record=search(case,steps,mode,OUT/"probe")
        if previous is not None:
            assert history[:-1]==previous[:-1],"prefix divergence"
        if mode=="off" and case.get("parity"):
            frozen,_=search(case,steps,"off",FROZEN)
            assert frozen==history,"frozen control divergence"
        previous=history
        if "forecast" in record:
            assert abs(sum(record["forecast"].values())+record["afterOwnTerminalMass"]-1)<1e-8
            for key,value in record["available"].items():
                assert -1e-8<=record["followed"].get(key,0)<=record["listed"].get(key,0)+1e-8<=value+2e-8<=1.000001
        arms[mode]=record
    save(out,dict(id=case["id"],focal=case["focal"],ownMove=steps[-1]["own"],arms=arms))
    return dict(id=case["id"],status="exported",sha256=digest(out),parity=bool(case.get("parity")))


def ranked(mapping):
    return sorted(mapping,key=lambda a:(-mapping[a],a))[:4]


def score(cases,receipts):
    rows=[]
    head,odds=read(transfer.HEAD),read(transfer.ODDS)
    for c,r in zip(cases,receipts,strict=True):
        assert c["id"]==r["id"]
        row=dict(panel=c["panel"],id=c["id"],turn=c["turn"],focal=c["focal"],status=r["status"])
        rows.append(row)
        if r["status"]!="exported":continue
        f=OUT/"exports"/(c["id"]+".json")
        assert digest(f)==r["sha256"]
        arms=read(f)["arms"]
        if any("forecast" not in arm for arm in arms.values()):
            row["status"]="incomplete search"
            continue
        fs=frames(c)
        side=c["responder"]
        stream=Stream(side)
        for ply,frame in enumerate(fs[:c["ply"]+2]):
            feat=stream.observe(frame[side],max(.001,frame["clocks"][int(side=="black")]))
            if feat is not None and ply<=c["ply"]:
                stream.record(fs[ply+1]["move"])
        move=fs[c["ply"]+2]["move"]
        menu=feat["legal"]
        assert move in menu
        cap,_,learned,_=proposals(side,fs[c["ply"]+1][side],menu,head,odds)
        native=arms["off"]
        row.update(status="scored",move=move,own=read(f)["ownMove"],menu=len(menu),
            oracle=int(move in ranked(dict(zip(menu,learned)))),oracleCapture=int(move in ranked(dict(zip(menu,cap)))),
            projected=int(move in ranked(native["forecast"])),projectedCapture=int(move in ranked(native["captureForecast"])),
            available=native["available"].get(move,0.),terminal=native["afterOwnTerminalMass"],
            modes={m:{k:a[k].get(move,0.) for k in ("listed","followed","available")}|
                dict(selected=a["choice"],roots=a["positiveRoots"],iterations=a["iterations"],expansions=a["expansions"]) for m,a in arms.items()})
    good=[r for r in rows if r["status"]=="scored"]
    def panel(rs):
        return dict(games=len(rs),
            **{k:mean(r[k] for r in rs) for k in ("oracle","oracleCapture","projected","projectedCapture","available","terminal")},
            zeroSupport=sum(r["available"]<=1e-12 for r in rs),
            listed={m:mean(r["modes"][m]["listed"] for r in rs) for m in MODES},
            followed={m:mean(r["modes"][m]["followed"] for r in rs) for m in MODES},
            changed={m:sum(r["modes"][m]["selected"]!=r["modes"]["off"]["selected"] for r in rs) for m in MODES})
    panels={c:panel([r for r in good if r["panel"]==c]) for c in sorted({r["panel"] for r in good})}
    all_cases=panel(good) if good else {}
    adequate=len(good)>=20 and len(panels)>=4
    prediction=bool(adequate and all_cases["projected"]>all_cases["projectedCapture"])
    depths=all_cases.get("followed",{})
    mechanism=bool(adequate and all(depths["learned"]>=depths[m]+.05 for m in ("off","capture")))
    save(OUT/"scored.json",rows)
    return dict(assigned=len(cases),scored=len(good),panels=panels,allCases=all_cases,predictionGate=prediction,mechanismGate=mechanism)


def main():
    with compute_slot(PLAN["id"]):
        OUT.mkdir(exist_ok=False)
        (OUT/"exports").mkdir()
        save(OUT/"protocol.json",PLAN)
        cases=register()
        save(OUT/"roster.json",cases)
        build()
        with ProcessPoolExecutor(max_workers=2) as pool:
            receipts=[]
            for receipt in pool.map(run_case,cases):
                receipts.append(receipt)
                print(receipt["id"],receipt["status"],flush=True)
        save(OUT/"sealed.json",receipts)
        result=score(cases,receipts)
        save(OUT/"result.json",result)
        print(json.dumps(result["allCases"]),flush=True)


if __name__=="__main__":
    main()
