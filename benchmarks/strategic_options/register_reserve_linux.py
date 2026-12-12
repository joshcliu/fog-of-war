"""Freeze the clock study and matched terminal interventions on the sealed panel."""
from datetime import datetime, timezone
import random
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.reserve_panel import DESIGN, HERE, LOCAL
from benchmarks.trajectory_value.register_middlegames import export
from benchmarks.submission_composition.study import read,save,sha


def main():
    d=read(DESIGN)
    timestamp=datetime.now(timezone.utc).isoformat()
    old=read(ROOT/"benchmarks/plans/sketch5-private-reply-throughput-2026-11-17-rc1.json")
    inputs=[LOCAL/name for name in ("private.json","reference.json","design.json","supply.json","provenance.json")]
    files=[DESIGN,Path(__file__),HERE/"reserve_panel.py",HERE/"anytime_history.py",HERE/"parallel_reserve.py",
           HERE/"reserve_linux.py",*inputs]
    hashes={**old["hashes"],**{str(f.relative_to(ROOT)):sha(f) for f in files}}
    library=ROOT/old["output"]/"reply-throughput.so"
    origins=read(LOCAL/"provenance.json")
    remote={k:v for k,v in origins.items() if k.startswith("results/sketch5-")}
    clock=dict(id=d["id"],output="results/"+d["id"],python=old["python"],resources=old["resources"],
               fixtures=str(inputs[0].relative_to(ROOT)),reference=str(inputs[1].relative_to(ROOT)),
               registeredAt=timestamp,library=str(library.relative_to(ROOT)),runner="benchmarks/strategic_options/reserve_linux.py",
               hashes=hashes,remoteHashes={**remote,str(library.relative_to(ROOT)):sha(library)},design=d)
    save(ROOT/"benchmarks/plans"/(d["id"]+".json"),clock)

    cases=read(inputs[0]);gold=read(inputs[1])
    choices={color:[(c,r) for c,r in zip(cases,gold,strict=True)
                    if c["side"]==color and c["row"]["move"]!=r["move"]] for color in ("white","black")}
    selected=[];seeds=set();openings=set()
    for _ in range(8):
        pair=[]
        for pool in choices.values():
            for c,ref in pool:
                if c["seed"] not in seeds and c["opening"] not in openings:
                    pair.append((c,ref));seeds.add(c["seed"]);openings.add(c["opening"]);break
        if len(pair)!=2:break
        selected.extend(pair)
    save(LOCAL/"interventions.json",[dict(folder=c["folder"],seed=c["seed"],side=c["side"],ply=c["row"]["ply"],
            actual=c["row"]["move"],alternative=r["move"]) for c,r in selected])
    if len(selected)<8:
        print("Insufficient distinct paired intervention supply",len(selected));return
    template=read(ROOT/"benchmarks/plans/sketch5-full-menu-release-2026-11-17-v1.json")
    rem={k:v for k,v in template["remoteHashes"].items() if k.endswith(("manifest.json","fogitos-v5.zip"))}
    records=[]
    for c,r in selected:
        folder=ROOT/c["folder"]
        game=dict(read(folder/"spec.json"),color=c["side"])
        frames=read(folder/"replay.json")["frames"]
        row=c["row"]
        assert frames[row["ply"]+1]["move"]==row["move"] and frames[row["ply"]][c["side"]]==c["views"][-1]
        evidence=dict(logDigest=row["digest"],traceRole=c["role"],reference=r,roots=len(row["roots"]))
        records.append((folder,game,c["opening"].split(),frames,(row["ply"],row["move"],r["move"],evidence)))
        f=folder/(c["role"]+".jsonl")
        rem[str(f.relative_to(ROOT))]=sha(f)
    orig=str((LOCAL/"origins").relative_to(ROOT))
    intervention=export(dict(origins=orig),records,rem)
    p={k:template[k] for k in ("python","payload","nativePython","resources","rosterPlan","branchWallSeconds",
                               "wallSeconds","opponents","maxSuffixPlies","runner")}
    jobs=[]
    for c in intervention.values():
        for oi,op in enumerate(p["opponents"]):
            for rep in (0,1):
                for a in (0,1):
                    jobs.append(dict(parent=c["index"],opponent=op,repeat=rep,action=a,seed=845177000+128*c["index"]+16*oi+2*rep))
    seeds={j["seed"] for j in jobs}
    for path in (ROOT/"benchmarks/plans").glob("*.json"):
        if "845177" in path.read_text():
            x=read(path)
            if isinstance(x,dict):assert not any(isinstance(j,dict) and j.get("seed") in seeds for j in x.get("jobs",[]))
    random.Random(845177).shuffle(jobs)
    pilot=[next(j for j in jobs if j["parent"]==j["repeat"]==0 and j["opponent"]==op and j["action"]==a)
           for op in p["opponents"] for a in (0,1)]
    ordered=[dict(index=i,**j) for i,j in enumerate(pilot+[j for j in jobs if j not in pilot])]
    inputs={k:v for k,v in template["hashes"].items() if Path(k).parts[0] in ("scripts","benchmarks","vendor","research")}
    for f in [DESIGN,Path(__file__),LOCAL/"private.json",LOCAL/"reference.json",LOCAL/"interventions.json",*(LOCAL/"origins").rglob("*.json")]:
        inputs[str(f.relative_to(ROOT))]=sha(f)
    assert all(sha(ROOT/k)==v for k,v in inputs.items())
    p.update(id=d["branchId"],output="results/"+d["branchId"],cases=intervention,jobs=ordered,hashes=inputs,
             remoteHashes=rem,discovery=orig,seedBase=845177000,repeats=2,design=str(DESIGN.relative_to(ROOT)),registeredAt=timestamp)
    save(ROOT/"benchmarks/plans"/(d["branchId"]+".json"),p)
    print(len(cases),"timed cases and",len(ordered),"terminal continuations in",len(selected),"families")


if __name__=="__main__":
    with compute_slot("freeze private comparison and balanced terminal interventions"):
        main()
