"""Seal outcome-selected development origins and independent private-trigger transfer origins."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from statistics import median
import json
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.trajectory_value.register_middlegames import export
from research.private_material_exchange import propose
from referee import FowBoard
import chess
from research.private_material_exchange import action_value, shared_policy

DESIGN=ROOT/"benchmarks/plans/private-material-exchange-2026-11-16-v1.json"


def mechanics():
    # Moving a pawn leaves the rook on a4 hanging to an independent capture.
    fen="7k/8/8/r7/R7/8/4P3/7K w - - 0 1"
    assert action_value({fen:1}, True, chess.Move.from_uci("e2e3")) == -5
    assert action_value({fen:1}, True, chess.Move.from_uci("a4a5")) == 5
    assert shared_policy([(1,{"":0,"a":4,"b":-3}),(2,{"":0,"a":-3,"b":2})],True)=="b"
    assert shared_policy([(1,{"":0,"a":-4}),(1,{"":0,"b":-4})],False)==""
    assert action_value({"8/P6k/8/8/8/8/7K/8 w - - 0 1":1},True,chess.Move.from_uci("a7a8q")) == 8
    assert action_value({"4r2k/8/8/8/8/8/4R3/4K3 w - - 0 1":1},True,chess.Move.from_uci("e2a2")) == -40
    assert action_value({"7k/8/8/3pP3/8/8/8/K7 w - d6 0 1":1},True,chess.Move.from_uci("e5d6")) == 1


def inspect(job):
    path, group, onset = job
    folder=ROOT/path
    spec=read(folder/"spec.json")
    frames=read(folder/"replay.json")["frames"]
    all_rows=list(map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()))
    if group=="development":
        rows=[max((r for r in all_rows if r["ply"]<onset),key=lambda r:r["ply"])]
    else:
        rows=[r for r in all_rows if 18 <= r["ply"] <= 76]
    timings=[]
    found=None
    last=None
    for row in rows:
        ply=row["ply"]
        view=frames[ply][spec["color"]]
        start=time.monotonic()
        last=propose(row,view)
        timings.append(time.monotonic()-start)
        if last["move"]!=last["native"]:
            assert last["native"]==frames[ply+1]["move"]
            found=(ply,last["native"],last["move"],dict(**last,cohort=group,privateObservation=view,
                                                       logDigest=row["digest"],selectorSeconds=timings[-1]))
            break
    return dict(folder=path,cohort=group,seed=spec["seed"],color=spec["color"],found=found,
                opening=[f["move"] for f in frames[1:9]],turns=len(timings),timings=timings,last=last if group=="development" else None)


def register():
    mechanics()
    d=read(DESIGN)
    source=ROOT/d["origin"]
    final=read(source/"independent-review.json")
    assert final["completed"]==128 and not final["failedAudits"] and not final["unplayed"]
    material=read(source/"direct-material-review.json")
    tasks=[]
    for m in material["games"]:
        if m["score"]==0 and m["durableDeficitPly"] is not None:
            tasks.append((str((source/"live"/m["id"]/"game").relative_to(ROOT)),"development",m["durableDeficitPly"]))
    for g in read(source/"protocol.json")["games"]:
        if g["arm"]=="live" and g["stage"]=="population" and g["opponent"]!="frozen":
            tasks.append((str((source/"live"/g["id"]/"game").relative_to(ROOT)),"transfer",None))
    assert Counter(t[1] for t in tasks)=={"development":9,"transfer":48}
    tasks.sort(key=lambda t:sha256(("private-material-exchange-v1/"+Path(t[0]).parent.name).encode()).digest())
    folder=ROOT/d["discovery"]
    if (folder/"screened.json").exists():
        observations=read(folder/"screened.json")
        assert [r["folder"] for r in observations]==[t[0] for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=6) as pool:
            observations=list(pool.map(inspect,tasks))
        folder.mkdir(exist_ok=False)
        save(folder/"screened.json",observations)
    used_open=set()
    used_seed=set()
    choices=[]
    def include(obs):
        f=ROOT/obs["folder"]
        choices.append((f,read(f/"spec.json"),obs["opening"],read(f/"replay.json")["frames"],obs["found"]))
        used_open.add(tuple(obs["opening"]))
        used_seed.add(obs["seed"])
    for obs in observations:
        if obs["cohort"]=="development" and obs["found"]:include(obs)
    groups={c:[r for r in observations if r["cohort"]=="transfer" and r["color"]==c and r["found"]] for c in ("white","black")}
    added=0
    while added<d["maximumProspectiveOrigins"] and any(groups.values()):
        for group in groups.values():
            while group:
                x=group.pop(0)
                if x["seed"] not in used_seed and tuple(x["opening"]) not in used_open:
                    include(x)
                    added+=1
                    break
            if added==d["maximumProspectiveOrigins"]:break
    times=sorted(t for x in observations for t in x["timings"])
    supply=dict(families=added,chosen=len(choices),allChanged=dict(Counter(r["cohort"] for r in observations if r["found"])),
                medianSeconds=median(times),p95Seconds=times[int(.95*(len(times)-1))],scoredTurns=len(times))
    if (folder/"supply.json").exists():assert read(folder/"supply.json")==supply
    else:save(folder/"supply.json",supply)
    print(supply,flush=True)
    if added<4:return
    prior=read(ROOT/d["prior"])
    plan={k:prior[k] for k in ("python","nativePython","resources","rosterPlan","branchWallSeconds","wallSeconds","maxSuffixPlies")}
    remote={}
    for arm in ("release","live"):
        base=source/arm/"package"
        manifest=read(base/"package-manifest.json")
        for n,v in manifest["files"].items():remote[str((base/n).relative_to(ROOT))]=v["sha256"]
        remote[str((base/"package-manifest.json").relative_to(ROOT))]=sha(base/"package-manifest.json")
    for obs in observations:
        for n in ("spec.json","replay.json","candidate.jsonl"):
            path=Path(obs["folder"])/n
            remote[str(path)]=sha(ROOT/path)
    origin_folder=str((folder/"origins").relative_to(ROOT))
    cases=export(dict(origins=origin_folder),choices,remote)
    opponents=["release","live"]
    jobs=[]
    for k,c in enumerate(cases.values()):
        for oi,op in enumerate(opponents):
            for repeat in range(d["repeats"]):
                seed=d["seedBase"]+k*128+oi*16+repeat*2
                for a in (0,1):jobs.append(dict(parent=k,repeat=repeat,opponent=op,action=a,seed=seed))
    rng=random.Random(d["seedBase"])
    rng.shuffle(jobs)
    pilot=[next(j for j in jobs if j["parent"]==0 and j["opponent"]==op and j["repeat"]==0 and j["action"]==a)
           for op in opponents for a in (0,1)]
    ordered=[dict(index=i,**j) for i,j in enumerate(pilot+[j for j in jobs if j not in pilot])]
    runner="benchmarks/material_exchange/study.py"
    plan.update(id=d["job"],output="results/"+d["job"],discovery=origin_folder,payload=str((source/"live/package").relative_to(ROOT)),
                defenders={arm:str((source/arm/"package").relative_to(ROOT)) for arm in opponents},
                opponents=opponents,cases=cases,jobs=ordered,seedBase=d["seedBase"],repeats=d["repeats"],runner=runner,
                registeredAt=datetime.now(timezone.utc).isoformat(),design=str(DESIGN.relative_to(ROOT)))
    pins={k:v for k,v in prior["hashes"].items() if k.startswith(("scripts/","benchmarks/","vendor/","research/"))}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    for path in [DESIGN,Path(__file__),ROOT/runner,ROOT/"research/private_material_exchange.py",*folder.rglob("*.json")]:
        pins[str(path.relative_to(ROOT))]=sha(path)
    plan.update(hashes=pins,remoteHashes=remote)
    save(ROOT/"benchmarks/plans"/(d["job"]+".json"),plan)


if __name__=="__main__":
    with compute_slot("seal the two private material-exchange panels"):
        register()
