"""Matched private replays, followed by conditional 180+2 games on Sketch5."""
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

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock.study import save,sha
from benchmarks.v6_carried_root_eval.build import build,HERE
from benchmarks.v6_carried_overlap.study import CHECKS,clustered_interval
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_streamed_search.study import packets,peak_kib,Worker,wire

FIELDS=(*CHECKS,"uciReceipt")
TIMES=("measuredSeconds","beliefSeconds","constructionSeconds","searchSeconds","overlappedSeconds",
       "scoreReady","scoreUsed","prefixMismatch","prefixRollbacks","scorerError","earlyUci","scoreEligible",
       "journalSeconds","restoreSeconds","restores")


def replay(plan,index):
    case=plan["cases"][index]
    seed,history=packets(case)
    out=ROOT/plan["output"]/f"case-{index}"
    out.mkdir()
    save(out/"context.json",dict(case=case,seed=seed,affinity=sorted(os.sched_getaffinity(0)),
         privateHash=hashlib.sha256(json.dumps([(a,v,b) for a,v,b,_ in history]).encode()).hexdigest()))
    panels=[(24,0),(24,1),(0,1),(0,0)]
    if index%2: panels.reverse()
    if index%4>=2: panels=panels[2:]+panels[:2]
    for rounds,enabled in panels:
        os.environ.update(FOW_ROOT_OVERLAP=str(enabled),FOW_CARRY_AUDIT="1",FOW_CARRY_TURNS=str(case["turn"]))
        worker=Worker(SimpleNamespace(brain=out.parent/"brain",engine=ROOT/plan["stockfish"],
                      seed=seed,rounds=rounds),"candidate",case["side"][0])
        try:
            rows=[]
            for seq,(own,views,bank,legal) in enumerate(history,1):
                deadline=time.monotonic()+max(.01,bank-min(2.,bank*.25))
                worker.send(wire(seq,own,"-",bank,deadline,views))
                row=worker.read(deadline+5)
                if not row or row["seq"]!=seq: raise ValueError(f"missing decision {seq}")
                rows.append(dict(seq=seq,bank=bank,legal=row["choice"] in legal,
                            **{k:row.get(k) for k in (*FIELDS,*TIMES)}))
            save(out/f"r{rounds}-arm{enabled}.json",dict(rows=rows,peakKiB=peak_kib(worker.proc.pid)))
        finally: worker.close()


def grade(plan):
    out=ROOT/plan["output"]
    panels={}
    for rounds in (24,0):
        data=[]
        for i,case in enumerate(plan["cases"]):
            arms=[json.loads((out/f"case-{i}"/f"r{rounds}-arm{mode}.json").read_bytes()) for mode in (0,1)]
            a,b=[arm["rows"][-1] for arm in arms]
            if a["bank"]!=b["bank"]:raise ValueError("mismatched bank")
            rows=[r for arm in arms for r in arm["rows"]]
            data.append(dict(case=i,seedFamily=case["folder"],legal=all(r["legal"] for r in rows),
                errors=sum(bool(r["scorerError"]) or r["prefixMismatch"] for r in rows),
                different=[k for k in FIELDS if a[k]!=b[k]],earlyCalls=b["earlyUci"],used=b["scoreUsed"],
                eligible=b["scoreEligible"],journalSeconds=b["journalSeconds"],overlapSeconds=b["overlappedSeconds"],
                controlSeconds=a["measuredSeconds"],candidateSeconds=b["measuredSeconds"],
                timeSavedFraction=1-b["measuredSeconds"]/a["measuredSeconds"],
                rollbacks=b["prefixRollbacks"],peakMiB=max(x["peakKiB"] for x in arms)/1024))
        panels[str(rounds)]=dict(rows=data,medianSaved=median(x["timeSavedFraction"] for x in data),
            paired95=clustered_interval(data),active=sum(x["used"]>0 and x["earlyCalls"]>0 for x in data))
    allrows=[r for panel in panels.values() for r in panel["rows"]]
    fixed=panels["24"]; live=panels["0"]
    gates=dict(complete=len(allrows)==16,privateAndLegal=all(r["legal"] and not r["errors"] for r in allrows),
               fixedExact=all(not r["different"] for r in fixed["rows"]),
               memory=max(r["peakMiB"] for r in allrows)<=4096,
               realOverlap=all(panel["active"]>=4 for panel in panels.values()),
               speed=all(panel["medianSaved"]>=.03 for panel in panels.values()))
    return dict(panels=panels,criteria=gates,qualified=all(gates.values()))


def main(plan,protocol):
    if state()!=1:raise RuntimeError("THP must be disabled")
    for path,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/path)!=pin: raise ValueError(path)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    (out/"protocol.json").write_bytes(protocol.read_bytes())
    binary=build(ROOT/plan["base"],out)
    save(out/"build.json",dict(sha256=sha(binary),sources={p.name:sha(p) for p in (out/"sources").iterdir()}))
    test=out/"uci-contract"
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",out/"sources",HERE/"contract.cpp","-o",test],check=True)
    result=subprocess.run([test,ROOT/plan["stockfish"]],capture_output=True,text=True,check=True)
    save(out/"contract.json",dict(stdout=result.stdout,binary=sha(test)))
    os.environ.update(FOW_ROOT_OVERLAP="0",FOW_CARRY_AUDIT="0")
    save(out/"parity.json",check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    allocation=hardware(plan["resources"],len(plan["cases"]))
    save(out/"allocation.json",allocation)
    lanes=allocation["lanes"]
    def one(i):
        with (out/f"worker-{i}.log").open("x") as log:
            return subprocess.run(["taskset","-c",",".join(map(str,lanes[i%len(lanes)])),sys.executable,"-Bu",
                                   __file__,protocol,str(i)],stdout=log,stderr=subprocess.STDOUT).returncode
    statuses=[]
    for first in range(0,len(plan["cases"]),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:
            statuses.extend(pool.map(one,range(first,min(len(plan["cases"]),first+len(lanes)))))
    save(out/"completion.json",dict(statuses=statuses))
    if any(statuses):raise RuntimeError(statuses)
    gate=grade(plan); save(out/"gate.json",gate)
    if gate["qualified"]:
        source=(ROOT/"benchmarks/v6_streamed_search/matches.py").read_text()
        source=replace(source,"FOW_STREAMED_SEARCH=","FOW_ROOT_OVERLAP=")
        source=replace(source,'r.get("rootHits",0)','r.get("scoreUsed",0)').replace('"stream"','"rootScores"')
        path=out/"games.py";path.write_text(source)
        spec=importlib.util.spec_from_file_location("root_score_games",path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.run_matches(plan,protocol,1)


if __name__=="__main__":
    protocol=Path(sys.argv[1]).resolve()
    plan=json.loads(protocol.read_bytes())
    if len(sys.argv)>2: replay(plan,int(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):main(plan,protocol)

