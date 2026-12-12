"""Paired whole-turn benchmark from identical live trees on two physical cores."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock.study import save, sha
from benchmarks.v6_carried_overlap.study import CHECKS, clustered_interval
from benchmarks.v6_covered_solve.build import build
from benchmarks.v6_covered_solve.deadline import run as deadline_contract
from benchmarks.v6_live_forks.controller import copy_worker, replace
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_streamed_search.study import Worker, packets, peak_kib, wire

FIELDS = (*CHECKS, "uciReceipt", "secondUciReceipt")
ENDPOINT = ("activeDigest","reserveDigest","positions","rootWorlds","freshWorlds","carriedWorlds","offPathWorlds")


def replay(plan, i):
    case = plan["cases"][i]
    seed, data = packets(case)
    folder = ROOT / plan["output"] / f"case-{i}"
    folder.mkdir()
    evidence = [(a,v,b) for a,v,b,_ in data]
    save(folder/"input.json", dict(case=case, seed=seed, cpus=sorted(os.sched_getaffinity(0)),
                                   privateSha256=hashlib.sha256(json.dumps(evidence).encode()).hexdigest()))
    target = case["turn"]
    os.environ.update(FOW_COVERED_SOLVE="0", FOW_CARRY_AUDIT="1", FOW_CARRY_TURNS=str(target))
    for rounds in ((24, 0) if i%2==0 else (0, 24)):
        args = SimpleNamespace(brain=folder.parent/"deadline-brain", engine=ROOT/plan["stockfish"],
                               seed=seed, rounds=rounds)
        original = Worker(args, "candidate", case["side"][0])
        try:
            for seq,(own,views,bank,legal) in enumerate(data[:-1],1):
                end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
                original.send(wire(seq,own,"-",bank,end,views))
                row=original.read(end+5)
                assert row and row["seq"]==seq and row["choice"] in legal
            own,views,bank,legal=data[-1]
            order = [0,1] if (i+(rounds==0))%2==0 else [1,0]
            for arm in order:
                actor, receipt = copy_worker(original)
                try:
                    actor.send(b"LABENABLE\n" if arm else b"LABDISABLE\n")
                    assert actor.read(time.monotonic()+5)=={}
                    started=time.monotonic()
                    end=started+max(.01,bank-min(2.,bank*.25))
                    actor.send(wire(target,own,"-",bank,end,views))
                    row=actor.read(end+5)
                    receipt_seconds=time.monotonic()-started
                    assert row and row["seq"]==target
                    save(folder/f"r{rounds}-a{arm}.json",dict(row=row,legal=row["choice"] in legal,
                         bank=bank,receiptSeconds=receipt_seconds,signature=receipt["signature"],
                         peakMiB=peak_kib(actor.proc.pid)/1024))
                finally: actor.close()
        finally: original.close()


def grade(plan,out):
    panels={}
    for rounds in (24,0):
        rows=[]
        for i,c in enumerate(plan["cases"]):
            a,b=[json.loads((out/f"case-{i}"/f"r{rounds}-a{j}.json").read_bytes()) for j in (0,1)]
            x,y=a["row"],b["row"]
            expected=x["rootWorlds"]>=256 and x["freshWorlds"]==0
            seconds=a["receiptSeconds"]-b["receiptSeconds"]
            rows.append(dict(case=i,seedFamily=Path(c["folder"]).name.split("-")[1],group=c["group"],
                sameFork=a["signature"]==b["signature"],legal=a["legal"] and b["legal"],expected=expected,
                covered=y["earlyCovered"],published=y["earlyUsed"],attempt=y["earlyAttempt"],
                clean=not any([x["earlyAttempt"],y["earlyInterrupted"],y["earlyStale"],y["earlyLaunchFailure"]]),
                maxPeakMiB=max(a["peakMiB"],b["peakMiB"]),parity=[k for k in FIELDS if x.get(k)!=y.get(k)],
                endpoint=[k for k in ENDPOINT if x.get(k)!=y.get(k)],fresh=y["freshWorlds"],
                serial=a["receiptSeconds"],enabled=b["receiptSeconds"],secondsSaved=seconds,
                timeSavedFraction=seconds/a["receiptSeconds"],overlap=y["overlappedSeconds"],
                iterations=[x["iterations"],y["iterations"]],expansions=[x["expansions"],y["expansions"]]))
        strata={}
        for key,subset in (("slow",[r for r in rows if r["group"]=="slow"]),
                           ("coveredSlow",[r for r in rows if r["group"]=="slow" and r["published"]]),
                           ("ordinary",[r for r in rows if r["group"]=="ordinary"])):
            if subset:
                strata[key]=dict(n=len(subset),saving=median(r["timeSavedFraction"] for r in subset),
                                 seconds=median(r["secondsSaved"] for r in subset),paired95=clustered_interval(subset),
                                 iterations=median(r["iterations"][1]/max(1,r["iterations"][0]) for r in subset),
                                 expansions=median(r["expansions"][1]/max(1,r["expansions"][0]) for r in subset))
        panels[str(rounds)]=dict(rows=rows,strata=strata)
    allrows=[r for p in panels.values() for r in p["rows"]]
    activated=[p["strata"].get("coveredSlow",{}) for p in panels.values()]
    timed=activated[1]
    gates=dict(complete=len(allrows)==2*len(plan["cases"]),
        valid=all(r["sameFork"] and r["legal"] and r["clean"] and r["maxPeakMiB"]<=4096 for r in allrows),
        endpoints=all(not r["endpoint"] for r in allrows),
        fixedParity=all(not r["parity"] for r in panels["24"]["rows"]),
        certificate=all((not r["attempt"] or r["covered"]==r["expected"]) and
                        (not r["published"] or r["fresh"]==0) for r in allrows),
        activation=all(g.get("n",0)>=1 for g in activated) and timed.get("n",0)>=3,
        slowSaving=all(g.get("saving",0)>=.05 for g in activated) and
                   panels["0"]["strata"]["slow"]["saving"]>=.03,
        ordinary=all(p["strata"]["ordinary"]["seconds"]>=-.035 for p in panels.values()),
        timedWork=timed.get("iterations",0)>=.80 and timed.get("expansions",0)>=.80)
    return dict(qualified=all(gates.values()),criteria=gates,panels=panels)


def main(plan,proto):
    if state()!=1: raise RuntimeError("THP must be disabled")
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/name)!=pin: raise ValueError(name)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    (out/"protocol.json").write_bytes(proto.read_bytes())
    exe=build(ROOT/plan["base"],out)
    save(out/"build.json",dict(sha256=sha(exe),labSha256=sha(out/"deadline-brain"),
                               sources={p.name:sha(p) for p in (out/"sources").iterdir()}))
    os.environ.update(FOW_COVERED_SOLVE="0",FOW_CARRY_AUDIT="0")
    save(out/"parity.json",check_parity(exe,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    jobs=[str(i) for i in range(len(plan["cases"]))]+["deadline"]
    allocation=hardware(plan["resources"],len(jobs))
    save(out/"allocation.json",allocation)
    lanes=allocation["lanes"]
    def one(i):
        with (out/f"worker-{jobs[i]}.log").open("x") as log:
            return subprocess.run(["taskset","-c",",".join(map(str,lanes[i%len(lanes)])),
                                   sys.executable,"-Bu",__file__,proto,jobs[i]],
                                  stdout=log,stderr=subprocess.STDOUT).returncode
    codes=[]
    for first in range(0,len(jobs),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:
            codes.extend(pool.map(one, range(first,min(first+len(lanes),len(jobs)))))
    save(out/"completion.json",dict(jobs=jobs,codes=codes))
    if any(codes): raise RuntimeError(codes)
    gate=grade(plan,out)
    save(out/"gate.json",gate)
    if gate["qualified"]:
        code=(ROOT/"benchmarks/v6_streamed_search/matches.py").read_text()
        code=replace(code,"FOW_STREAMED_SEARCH=","FOW_COVERED_SOLVE=")
        code=replace(code,'r.get("rootHits",0)','r.get("earlyUsed",0)').replace('"stream"','"overlap"')
        path=out/"games.py"
        path.write_text(code)
        spec=importlib.util.spec_from_file_location("covered_games",path)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.run_matches(plan,proto,1)


if __name__=="__main__":
    proto=Path(sys.argv[1]).resolve()
    plan=json.loads(proto.read_bytes())
    if len(sys.argv)==2:
        with compute_slot(plan["id"]): main(plan,proto)
    elif sys.argv[2]=="deadline":
        out=ROOT/plan["output"]
        save(out/"deadline.json",deadline_contract(plan,out))
    else: replay(plan,int(sys.argv[2]))
