"""Reconstruct each previously identified missing reply from Fogitos' own ledger."""
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

ID="sketch5-missing-reply-replay-2026-11-18-v1"


def register():
    audit=read(ROOT/"results/local-opponent-memory-support-audit-2026-11-18-v1.json")
    memory=read(ROOT/"benchmarks/plans/sketch5-opponent-memory-2026-11-18-v1.json")
    old=read(ROOT/"benchmarks/plans/sketch5-full-belief-tactical-coverage-2026-11-18-v1.json")
    inputs={f:sha(ROOT/f) for f in [old["runner"],"benchmarks/continual_search/resources.py","benchmarks/compute_slot.py",
                                      "benchmarks/submission_composition/study.py",str(Path(__file__).relative_to(ROOT))]}
    remote={old["archive"]:sha(ROOT/old["archive"])}
    directory=ROOT/"results/local-missing-reply-replay-inputs-2026-11-18-v1";directory.mkdir(exist_ok=False)
    by=defaultdict(list);cases=[]
    for r in audit["misses"]:by[r["id"]].append(r)
    for number,(key,misses) in enumerate(sorted(by.items())):
        panel,index=key.split("-")
        c=read(ROOT/memory["method"]["panels"][panel])["cases"][index]
        folder=ROOT/c["sourceFolder"];side=c["side"];last=c["ply"]
        launches=[(f,read(f)) for f in folder.glob("*.launch.json")]
        file,info=next((f,s) for f,s in launches if s.get("candidate")=="Fogitos v5 — combined correctness repair")
        trace=file.with_name(file.name.replace(".launch.json",".jsonl"))
        frames=read(folder/"replay.json")["frames"]
        turns=[]
        for r in map(json.loads,trace.read_text().splitlines()):
            if r["ply"]>last:break
            stats=[r[k] for k in ("inputWorlds","currentWorlds","cursorDepth","enumerationComplete","truncated")]
            stats+=[r["snapshot"]["generation"],r["transitions"],r["completedEndpoints"]]
            turns.append(dict(ply=r["ply"],steps=[s["steps"] for s in r["slices"]],stats=stats,digest=r["digest"],
                              coverage=r["snapshot"]["coverage"],roots=r["roots"] if r["ply"]==last else []))
        assert turns[-1]["ply"]==last and turns[-1]["roots"]
        owns={str(k):frames[k+1]["move"] for k in range(last) if (k%2==0)==(side=="white")}
        name=f"case-{number:02d}"; private=directory/(name+".json")
        save(private,dict(side=side,seed=info["seed"],views=[f[side] for f in frames[:last+1]],own=owns,turns=turns,anchors=[last]))
        inputs[str(private.relative_to(ROOT))]=sha(private)
        for f in [file,trace,folder/"replay.json"]:remote[str(f.relative_to(ROOT))]=sha(f)
        cases.append(dict(id=name,original=key,private=str(private.relative_to(ROOT)),seed=info["seed"],anchors=[last]))
    plan=dict(id=ID,output="results/"+ID,archive=old["archive"],runner=old["runner"],cases=cases,hashes=inputs,remoteHashes=remote,
              python=old["python"],resources=dict(old["resources"],maximumWorkers=3),
              design="Rebuild exactly the three origins where a real reply was absent on all 32 roots, preserving replay mismatches and fit outcomes. Check actor seed, prefix digest, eight work counters and membership of every live root. Only after the full private endpoint is sealed, count boards supporting each previously missing action and compare to its 32-root probability. This is a selected explanatory census, never a strength test.")
    save(ROOT/"benchmarks/plans"/(ID+".json"),plan)
    print([(c["original"],c["seed"]) for c in cases])


if __name__=="__main__":
    with compute_slot("register three missed-reply ledger reconstructions"):register()
