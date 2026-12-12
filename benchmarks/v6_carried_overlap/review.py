"""Independently verify trial provenance, legal choices, modes, pairings and published summaries."""
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_carried_overlap.study import CHECKS, grade, packets

def read(path):
    return json.loads(path.read_bytes())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def review(out):
    plan=read(out/"protocol.json")
    assert sha(out/"protocol.json")==sha(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    for path,expected in (plan["hashes"]|plan["remoteHashes"]).items():
        local=ROOT/path
        if path==plan["stockfish"] and not local.exists():
            local=ROOT/"results/sketch5-obscuro-overflow-arena-release-2026-11-18/assets/stockfish14"
        assert sha(local)==expected,path
    build=read(out/"build.json")
    assert sha(out/"brain")==build["sha256"] and all(sha(out/"sources"/p)==digest for p,digest in build["sources"].items())
    assert read(out/"completion.json")=={"failedStreams":{}}
    lanes=read(out/"allocation.json")["lanes"]
    assert all(len(l)==4 for l in lanes) and len({x for l in lanes for x in l})==4*len(lanes)
    rows=[]
    for i,case in enumerate(plan["streams"]):
        folder=out/f"stream-{i:02d}"
        receipt=read(folder/"private.json")
        seed,stream=packets(dict(case,turn=max(t["turn"] for t in case["targets"])))
        assert receipt["seed"]==seed and receipt["cpus"]==sorted(lanes[i%len(lanes)])
        assert receipt["order"]==[i%2,1-i%2] and receipt["stream"]==case
        assert receipt["privateSha256"]==hashlib.sha256(json.dumps([(a,v,b) for a,v,b,_ in stream]).encode()).hexdigest()
        reference=ROOT/case["folder"]/(case["side"]+".jsonl.gz")
        historical=list(map(json.loads,gzip.decompress(reference.read_bytes()).splitlines()))
        timings=[]
        for mode in (0,1):
            group=list(map(json.loads,(folder/f"mode-{mode}.jsonl").read_text().splitlines()))
            assert [x["turn"] for x in group]==[t["turn"] for t in case["targets"]]
            for r,t in zip(group,case["targets"]):
                h=historical[r["turn"]-1]
                assert h["decision"]==r["turn"] and h["beliefSeconds"]==t["historicBeliefSeconds"] and h["freshWorlds"]==t["historicFresh"]
                _,_,bank,legal=stream[r["turn"]-1]
                assert r["bank"]==bank and r["legal"]==(r["choice"] in legal)
                assert r["measuredSeconds"]>0 and 0<=r["fullCarryUsed"]<=r["carryUsed"]<=r["carryLaunched"]<=mode
                assert r["harvestWorkSeconds"]+1e-7>=r["overlappedSeconds"]>=0
                if r["fullCarryUsed"]: assert r["freshWorlds"] in (0,None)
            timings.append(group)
        for spec,a,b in zip(case["targets"],*timings):
            rows.append(dict(stream=i,turn=a["turn"],stratum=spec["stratum"],differentFields=[k for k in CHECKS if a[k]!=b[k]],
                saved=1-b["measuredSeconds"]/a["measuredSeconds"],serial=a["measuredSeconds"],candidate=b["measuredSeconds"]))
    report=read(out/"gate.json")
    assert report==grade(out,plan) and len(rows)==115
    for k,group in report["summary"].items():
        panel=[r for r in rows if (r["stratum"]==k or (k=="slow" and r["stratum"]!="ordinary"))]
        assert median(r["saved"] for r in panel)==group["medianSaving"] and sum(not r["differentFields"] for r in panel)==group["exact"]
    return dict(study=plan["id"],pairedTargets=len(rows),wires=len(rows)*2,lanes=len(lanes),sourcePins=len(build["sources"]),
                gradeSha256=sha(out/"gate.json"),verified=True)

if __name__=="__main__":
    with compute_slot("Audit paired carried-tree study"):
        report=review(Path(sys.argv[1]))
        with Path(sys.argv[2]).open("x") as f:json.dump(report,f,indent=2);f.write("\n")
        print(json.dumps(report))

