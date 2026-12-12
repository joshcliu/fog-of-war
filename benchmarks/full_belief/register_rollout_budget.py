"""Freeze only actor-visible inputs for a paired rollout test."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha

HERE=Path(__file__).resolve().parent
def opening(moves):
    return hashlib.sha256(" ".join(moves).encode()).hexdigest()


def register():
    design=read(HERE/"rollout_budget_design.json")
    twin,mid=(read(ROOT/design[k]) for k in ("twins","middle"))
    selected=read(ROOT/twin["discovery"]/"selection.json")
    origins=[]
    source_pins={}
    removed=[]
    seeds=set()
    openings=set()
    def load_private(plan,c):
        path=ROOT/plan["discovery"]/c["id"]/(c["side"]+"-private.json")
        source_pins[str(path.relative_to(ROOT))]=sha(path)
        transcript=read(path)
        assert transcript["side"]==c["side"] and len(transcript["observations"])==c["ply"]+1
        return transcript["observations"]
    def add(panel,index,c,trace,row,views,op):
        assert row["ply"]==c["ply"] and c["actions"][0]==row["move"] and len(c["actions"])==2
        assert len(set(c["actions"]))==2 and len(row["roots"])<=32
        source_pins[str(trace.relative_to(ROOT))]=sha(trace)
        origins.append(dict(panel=panel,index=index,originSeed=c["originSeed"],side=c["side"],ply=c["ply"],
                            actions=c["actions"],roots=row["roots"],views=views,opening=op))
    for index,s in enumerate(selected):
        c=twin["cases"][str(2*index)]
        archive=read(ROOT/"benchmarks/plans"/(s["study"]+".json"))
        trace=ROOT/archive["output"]/f"branch-{s['branches'][0]:04d}"/c["side"]/"private-rpc.jsonl"
        with trace.open() as f:
            packet=next(z["value"] for z in map(json.loads,f) if z["direction"]=="output" and "row" in z["value"])
        views=load_private(twin,c)
        assert packet["observation"]==views[-1] and set(c["actions"])<=set(packet["legal"])
        add("twin",index,c,trace,packet["row"],views,s["opening"])
        seeds.add(c["originSeed"]);openings.add(s["opening"])
    for key,c in mid["cases"].items():
        op=opening(c["opening"].split())
        if op in openings or c["originSeed"] in seeds:
            removed.append(key)
            continue
        game=ROOT/c["sourceFolder"]
        trace=game/"candidate.jsonl"
        assert read(game/"candidate.launch.json")["candidate"]=="Fogitos v5 — combined correctness repair"
        row=next(r for r in map(json.loads,trace.read_text().splitlines()) if r["ply"]==c["ply"])
        views=load_private(mid,c)
        assert views[-1]==read(game/"replay.json")["frames"][c["ply"]][c["side"]]
        add("middle",c["index"],c,trace,row,views,op)
    directory=ROOT/"results/local-paired-rollout-inputs-2026-11-18-v1"
    directory.mkdir(exist_ok=False)
    save(directory/"origins.json",origins)
    save(directory/"provenance.json",dict(sourcePins=source_pins,excludedMiddle=removed))
    files=[HERE/"rollout_budget.py",HERE/"rollout_budget_design.json",Path(__file__),directory/"origins.json",
           directory/"provenance.json",ROOT/design["model"]]
    files.extend(ROOT/n for n in ("research/full_menu_player.py","benchmarks/compute_slot.py",
                                  "benchmarks/submission_composition/study.py","vendor/mit-starter/referee.py",
                                  "vendor/mit-starter/uniform_random.py"))
    plan=dict(id=design["id"],output="results/"+design["id"],origins=str((directory/"origins.json").relative_to(ROOT)),
              hashes={str(f.relative_to(ROOT)):sha(f) for f in files},method=design)
    save(ROOT/"benchmarks/plans"/(plan["id"]+".json"),plan)
    print("Registered origins",len(origins),"excluded middlegame origins",len(removed))
if __name__=="__main__":register()
