"""Measure the first accepted board on the final private observation in each turn."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock.study import save,sha
from benchmarks.v6_filter_witness.build import build
from benchmarks.v6_streamed_search.study import packets,Worker,wire

ENDPOINT=("activeDigest","reserveDigest","positions","reserveBoards","empty","reserveAttempts","reserveSuccesses")


def replay(plan,index):
    spec=plan["streams"][index]
    parent=ROOT/plan["reference"]/f"stream-{index:02d}"/"mode-0.jsonl"
    reference={r["turn"]:r for r in map(json.loads,parent.read_text().splitlines())}
    targets={r["turn"]:r for r in spec["targets"]}
    if targets.keys()!=reference.keys():raise ValueError("reference roster differs")
    out=ROOT/plan["output"]/f"stream-{index:02d}"
    out.mkdir()
    seed,history=packets(dict(spec,turn=max(targets)))
    worker=Worker(SimpleNamespace(brain=out.parent/"brain",engine="-",seed=seed,rounds=24),"candidate",spec["side"][0])
    try:
        with (out/"decisions.jsonl").open("x") as f:
            for seq,(own,views,bank,legal) in enumerate(history,1):
                start=time.monotonic()
                deadline=start+max(.01,bank-min(2.,bank*.25))
                worker.send(wire(seq,own,"-",bank,deadline,views))
                row=worker.read(start+300)
                if not row or row["seq"]!=seq or row["stockfishCalls"]:raise ValueError("invalid passive replay")
                row.update(bank=bank,views=len(views))
                if seq in targets:
                    row["different"]=[k for k in ENDPOINT if row[k]!=reference[seq][k]]
                    row["stratum"]=targets[seq]["stratum"]
                print(json.dumps(row),file=f,flush=True)
    finally:worker.close()
    save(out/"context.json",dict(seed=seed,case=spec,cpu=sorted(os.sched_getaffinity(0)),
         privateHash=hashlib.sha256(json.dumps([(a,v,b) for a,v,b,_ in history]).encode()).hexdigest()))


def grade(plan,out):
    targets=[];decisions=0
    five={(r["folder"],r["side"],r["turn"]) for r in plan["previouslyIneligible"]}
    for i,s in enumerate(plan["streams"]):
        rows=list(map(json.loads,(out/f"stream-{i:02d}"/"decisions.jsonl").read_text().splitlines()))
        assert len(rows)==max(r["turn"] for r in s["targets"])
        for r in rows:
            hit=bool(r["candidate"])
            assert hit==r["committed"] and (not hit or (1<=r["candidate"]<=r["generated"]
                    and 0<=r["firstS"]<=r["enumeratedS"]+1e-8 and r["enumeratedS"]<=r["endS"]+1e-8))
            if "stratum" in r:
                targets.append(dict(r,stream=i,side=s["side"],family=s["seedFamily"],
                    oldIneligible=(s["folder"],s["side"],r["seq"]) in five))
        decisions+=len(rows)
    def group(rr):
        found=[r for r in rr if r["candidate"]]
        def q(field,frac):
            if not found:return None
            ordered=sorted(r[field] for r in found)
            return ordered[math.ceil(len(found)*frac)-1]
        return dict(n=len(rr),hit=len(found),mismatch=sum(bool(r["different"]) for r in rr),
            atLeast250ms=sum(r["withinBankS"]>=.25 for r in rr),atLeast1s=sum(r["withinBankS"]>=1 for r in rr),
            overflow=sum(r["overflowed"] for r in rr),medianFirstS=median(r["firstS"] for r in found) if found else None,
            p90FirstS=q("firstS",.9),medianRemainingS=median(r["withinBankS"] for r in rr) if rr else None,
            medianEndS=median(r["endS"] for r in rr) if rr else None,
            medianCandidateIndex=median(r["candidate"] for r in found) if found else None,
            medianRemainingFraction=median(r["withinBankS"]/r["endS"] for r in found if r["endS"]>0) if found else None)
    groups={k:group(rr) for k,rr in dict(slow=[r for r in targets if r["stratum"]!="ordinary"],
        ordinary=[r for r in targets if r["stratum"]=="ordinary"],oldIneligible=[r for r in targets if r["oldIneligible"]],
        slowNoFresh=[r for r in targets if r["stratum"]=="noFresh"],slowFresh=[r for r in targets if r["stratum"]=="fresh"]).items()}
    gate=dict(endpoint=len(targets)==115 and all(not r["different"] for r in targets),
              slow=groups["slow"]["n"]==94 and groups["slow"]["atLeast250ms"]>=47,
              late=groups["oldIneligible"]["n"]==5 and groups["oldIneligible"]["atLeast250ms"]>=3)
    return dict(groups=groups,decisions=decisions,criteria=gate,qualifies=all(gate.values()),targets=targets)


def main(plan,protocol):
    if state()!=1:raise RuntimeError("THP must be off")
    for path,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/path)!=pin:raise ValueError(path)
    out=ROOT/plan["output"];out.mkdir(exist_ok=False)
    (out/"protocol.json").write_bytes(protocol.read_bytes())
    exe=build(ROOT/plan["base"],out)
    save(out/"build.json",dict(brain=sha(exe),sources={p.name:sha(p) for p in (out/"sources").iterdir()}))
    allocation=hardware(plan["resources"],len(plan["streams"]))
    save(out/"allocation.json",allocation)
    lanes=allocation["lanes"]
    def one(i):
        with (out/f"worker-{i}.log").open("x") as log:
            return subprocess.run(["taskset","-c",",".join(map(str,lanes[i%len(lanes)])),sys.executable,"-Bu",
                                   __file__,protocol,str(i)],stdout=log,stderr=subprocess.STDOUT).returncode
    codes=[]
    for first in range(0,len(plan["streams"]),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:
            codes.extend(pool.map(one,range(first,min(first+len(lanes),len(plan["streams"])))))
    save(out/"completion.json",dict(codes=codes))
    if any(codes):raise RuntimeError(codes)
    save(out/"summary.json",grade(plan,out))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();plan=json.loads(path.read_bytes())
    if len(sys.argv)>2:replay(plan,int(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):main(plan,path)

