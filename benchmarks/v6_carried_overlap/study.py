"""Evaluate whole private streams and qualify a carried-tree implementation for games."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.paper_clock.study import save, sha
from benchmarks.misty_thp.launch import state
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_streamed_search.study import packets, peak_kib, Worker, wire, STRUCTURE, POLICY
from benchmarks.v6_carried_overlap.build import build, HERE
from benchmarks.v6_live_forks.controller import replace

CHECKS=(*STRUCTURE,*POLICY,"empty","reserveBoards","reserveAttempts","reserveSuccesses","pmax","mixedActions","stockfishCalls")
MEASURES=("measuredSeconds","beliefSeconds","constructionSeconds","searchSeconds","carryLaunched",
          "carryUsed","fullCarryUsed","overlappedSeconds","harvestWorkSeconds")


def case_worker(plan,index):
    case=plan["streams"][index]
    out=ROOT/plan["output"]/f"stream-{index:02d}"
    out.mkdir()
    seed,stream=packets(dict(case,turn=max(r["turn"] for r in case["targets"])))
    ids={r["turn"] for r in case["targets"]}
    order=[index%2,1-index%2]
    save(out/"private.json",dict(seed=seed,stream=case,order=order,cpus=sorted(os.sched_getaffinity(0)),
         privateSha256=hashlib.sha256(json.dumps([(a,v,b) for a,v,b,_ in stream]).encode()).hexdigest()))
    for mode in order:
        os.environ.update(FOW_CARRY_OVERLAP=str(mode),FOW_CARRY_AUDIT="1",
                          FOW_CARRY_TURNS=" ".join(map(str,sorted(ids))))
        bot=Worker(SimpleNamespace(brain=out.parent/"brain",engine=ROOT/plan["stockfish"],rounds=24,seed=seed),
                   "candidate",case["side"][0])
        try:
            with (out/f"mode-{mode}.jsonl").open("x") as log:
                for turn,(own,views,bank,legal) in enumerate(stream,1):
                    deadline=time.monotonic()+180
                    bot.send(wire(turn,own,"-",bank,deadline,views))
                    row=bot.read(deadline+3)
                    if not row or row.get("seq")!=turn:raise RuntimeError(f"missing turn {turn}")
                    if row["choice"]!="-" and row["choice"] not in legal: raise ValueError("illegal move")
                    if turn in ids:
                        receipt={k:row.get(k) for k in (*CHECKS,*MEASURES)}
                        receipt.update(turn=turn,peakKiB=peak_kib(bot.proc.pid),legal=row["choice"] in legal,bank=bank)
                        print(json.dumps(receipt),file=log,flush=True)
        finally: bot.close()


def clustered_interval(rows):
    groups={}
    for r in rows: groups.setdefault(r["seedFamily"],[]).append(r["timeSavedFraction"])
    groups=list(groups.values())
    rng=random.Random(56001)
    medians=[]
    for _ in range(2000):
        sample=[x for _ in groups for x in rng.choice(groups)]
        medians.append(median(sample))
    medians.sort()
    return [medians[49],medians[1949]]


def grade(out,plan):
    rows=[]
    for i,s in enumerate(plan["streams"]):
        directory=out/f"stream-{i:02d}"
        arms=[]
        for mode in (0,1):
            raw=list(map(json.loads,(directory/f"mode-{mode}.jsonl").read_text().splitlines()))
            assert [r["turn"] for r in raw]==[r["turn"] for r in s["targets"]]
            arms.append(raw)
        for spec,a,b in zip(s["targets"],*arms):
            assert a["bank"]==b["bank"]
            differences=[k for k in CHECKS if a[k]!=b[k]]
            rows.append(dict(stream=i,seedFamily=s["seedFamily"],**spec,
                legal=a["legal"] and b["legal"],differentFields=differences,replayFresh=a["freshWorlds"],
                used=b["carryUsed"],fullUsed=b["fullCarryUsed"],memoryMiB=max(a["peakKiB"],b["peakKiB"])/1024,
                controlSeconds=a["measuredSeconds"],candidateSeconds=b["measuredSeconds"],
                savedSeconds=a["measuredSeconds"]-b["measuredSeconds"],
                timeSavedFraction=1-b["measuredSeconds"]/a["measuredSeconds"],
                overlapSeconds=b["overlappedSeconds"],harvestSeconds=b["harvestWorkSeconds"]))
    groups={"slow":[r for r in rows if r["stratum"]!="ordinary"]}
    for k in ("noFresh","fresh","ordinary"): groups[k]=[r for r in rows if r["stratum"]==k]
    summary={k:dict(n=len(rr),reused=sum(x["used"] for x in rr),fullUsed=sum(x["fullUsed"] for x in rr),
                   zeroFresh=sum(x["replayFresh"]==0 for x in rr),legal=sum(x["legal"] for x in rr),
                   exact=sum(not x["differentFields"] for x in rr),
                   medianSaving=median(x["timeSavedFraction"] for x in rr),paired95=clustered_interval(rr),
                   medianSavedSeconds=median(x["savedSeconds"] for x in rr),medianOverlapSeconds=median(x["overlapSeconds"] for x in rr),
                   medianSerialSeconds=median(x["controlSeconds"] for x in rr)) for k,rr in groups.items()}
    gate=dict(allTrials=len(rows)==115 and [summary[k]["n"] for k in ("noFresh","fresh","ordinary")]==[79,15,21],
              parity=all(not r["differentFields"] and r["legal"] for r in rows),
              footprint=max(r["memoryMiB"] for r in rows)<=4096,
              used=summary["noFresh"]["reused"]>=40, time=summary["noFresh"]["medianSaving"]>=.03,
              slow=summary["slow"]["medianSaving"]>0,ordinary=summary["ordinary"]["medianSaving"]>=-.05)
    return dict(summary=summary,criteria=gate,qualifies=all(gate.values()),positions=rows)


def matches_source():
    original=(HERE.parent/"v6_streamed_search/matches.py").read_text()
    return replace(replace(original,'FOW_STREAMED_SEARCH=', 'FOW_CARRY_OVERLAP='),'r.get("rootHits",0)','r.get("carryUsed",0)').replace('"stream"','"harvest"')


def main(protocol,plan):
    if state()!=1: raise RuntimeError("THP expected disabled")
    for path,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/path)!=pin: raise ValueError("pin mismatch: "+path)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol,out/"protocol.json")
    binary=build(ROOT/plan["base"],out)
    save(out/"build.json",dict(sha256=sha(binary),sources={p.name:sha(p) for p in (out/"sources").iterdir()}))
    for tag,src in (("draft-contract",HERE/"contracts.cpp"),("reserve-contract",out/"sources/contracts.cpp")):
        subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",out/"sources",src,"-o",out/tag],check=True)
        result=subprocess.run([out/tag],check=True,capture_output=True,text=True)
        save(out/(tag+".json"),dict(stdout=result.stdout))
    os.environ["FOW_CARRY_OVERLAP"]="0"
    save(out/"disabled-parity.json",check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    allocation=hardware(plan["resources"],len(plan["streams"]))
    lanes=allocation["lanes"]
    save(out/"allocation.json",allocation)
    def one(i):
        with (out/f"stream-{i:02d}.log").open("x") as log:
            lane=lanes[i%len(lanes)]
            return subprocess.run(["taskset","-c",",".join(map(str,lane)),sys.executable,"-Bu",__file__,protocol,str(i)],
                                  stdout=log,stderr=subprocess.STDOUT).returncode
    errors={}
    for start in range(0,len(plan["streams"]),len(lanes)):
        indices=list(range(start,min(start+len(lanes),len(plan["streams"]))))
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            errors.update((i,rc) for i,rc in zip(indices,pool.map(one,indices)) if rc)
    save(out/"completion.json",dict(failedStreams=errors))
    if errors:raise RuntimeError(f"failed streams: {errors}")
    result=grade(out,plan)
    save(out/"gate.json",result)
    if result["qualifies"]:
        path=out/"games.py"
        path.write_text(matches_source())
        import importlib.util
        spec=importlib.util.spec_from_file_location("carry_games",path)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.run_matches(plan,protocol,1)


if __name__=="__main__":
    protocol=Path(sys.argv[1]).resolve()
    plan=json.loads(protocol.read_bytes())
    if len(sys.argv)>2:case_worker(plan,int(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):main(protocol,plan)

