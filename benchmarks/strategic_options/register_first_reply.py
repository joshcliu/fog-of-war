"""Blindly select early-reply disagreements and register matched private restarts on Sketch5."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from math import isfinite
from pathlib import Path
import json
import random
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.strategic_options.first_reply_study import BEAM, DESIGN, HERE, LIB, OUT, PLAN, WEIGHTS, FirstReply, compute_slot, read, save, sha, torch
from benchmarks.strategic_options.policy import safe_menu
from benchmarks.strategic_options.reply_beam import FAMILY,PARENT
from benchmarks.trajectory_value.register_middlegames import export


def digest(text):
    return sha256(text.encode()).hexdigest()


def excluded():
    seeds=set()
    opens=set()
    files=[FAMILY,PARENT]
    for part in read(FAMILY).values():
        for entry in part:
            seeds.add(entry["seed"]);opens.add(entry["opening"])
    for part in read(PARENT).values():
        if not isinstance(part,list):continue
        for entry in part:
            if not isinstance(entry,dict) or "group" not in entry:continue
            opens.add(entry["group"])
            if "spec" in entry:seeds.add(entry["spec"]["seed"])
    earlier=[PLAN,*(ROOT/"benchmarks/plans"/(s+".json") for s in read(BEAM)["transfer"])]
    for path in earlier:
        files.append(path)
        for c in read(path)["cases"].values():
            seeds.add(c["originSeed"]);opens.add(digest(c["opening"]))
    for name,file in (("local-parallel-reserve","private"),("local-history-plans-package","private-fixtures"),
                      ("local-fresh-reply-plans","private-fixtures")):
        path=ROOT/"results"/(name+"-2026-11-17-v1")/(file+".json")
        files.append(path)
        for r in read(path):
            opens.add(digest(r["opening"]))
            if "seed" in r:seeds.add(r["seed"])
    folder=ROOT/"results/local-history-weighted-strategic-plans-2026-11-17-v1"
    for filename in read(folder/"sealed.json"):
        files.append(folder/filename)
        c=read(folder/filename)
        seeds.add(c["seed"])
        if "opening" in c:opens.add(digest(c["opening"]))
    king=ROOT/"results/sketch5-conditional-king-2026-11-17-v1/protocol.json"
    files.append(king)
    fit=[g for g in read(king)["games"] if g["split"]=="fit"]
    seeds.update(int(g["family"].rsplit("/",1)[1]) for g in fit)
    return seeds,opens,{g["opening"] for g in fit},files


def select():
    assert not (OUT/"selection.json").exists()
    torch.set_num_threads(1)
    model=FirstReply(LIB,WEIGHTS)
    used,opens,long_opens,files=excluded()
    stats=Counter(excludedSeeds=len(used),excludedOpenings=len(opens))
    pool=[]
    for name in read(DESIGN)["sources"]:
        study=ROOT/"results"/name
        plan=read(study/"protocol.json")
        assert plan["labels"]["release"]=="Fogitos v5 — combined correctness repair"
        for game in plan["games"]:
            if game["stage"]!="population":continue
            if game["seed"] in used:
                stats["trainingOrPreviousSeed"]+=1
                continue
            folder=study/game["arm"]/game["id"]/"game"
            for role in ("candidate","opponent"):
                launch=folder/(role+".launch.json")
                if not launch.is_file() or read(launch)["candidate"]!=plan["labels"]["release"]:continue
                seat=game["color"] if role=="candidate" else ("black" if game["color"]=="white" else "white")
                pool.append((folder,seat,role,game["seed"]))
        files.append(study/"protocol.json")
    pool.sort(key=lambda x:digest("first-reply-reversals-v1/"+str(x[0].relative_to(ROOT))+"/"+x[2]))
    chosen={"white":[],"black":[]}
    samples=[]
    for folder,seat,role,seed in pool:
        if len(chosen[seat])>=8 or seed in used:continue
        replay=read(folder/"replay.json")
        frames=replay["frames"]
        assert replay[seat]==read(folder/(role+".launch.json"))["candidate"]
        opening=" ".join(f["move"] for f in frames[1:9])
        if len(frames)<18 or digest(opening) in opens or digest(" ".join(f["move"] for f in frames[1:17])) in long_opens:
            stats["shortOrOverlappingOpening"]+=1
            continue
        stats["gameStreamsEvaluated"]+=1
        used_windows=set()
        with (folder/(role+".jsonl")).open() as f:
            for row in map(json.loads,f):
                ply=row["ply"]
                if ply>95:break
                window=(ply-16)//20
                if window<0 or window in used_windows or not (0<len(row["roots"])<=32):continue
                safe=safe_menu(row);values=(row.get("kingGuard") or {}).get("values") or {}
                alts=[a for a in safe if a!=row["move"] and isinstance(values.get(a),(float,int)) and isfinite(values[a])]
                if not alts or row["move"] not in safe:continue
                used_windows.add(window)
                actions=[row["move"],min(alts,key=lambda a:(-values[a],a))]
                views=[fr[seat] for fr in frames[:ply+1]]
                assert ply%2==int(seat=="black") and frames[ply+1]["move"]==actions[0]
                assert all(observation(FowBoard(s),seat=="white")==views[-1] for s in row["roots"])
                start=monotonic()
                r=model.decide(row,views,actions,start+.75)
                elapsed=monotonic()-start
                assert not r["changed"] or r["seconds"]<=.75
                evidence={k:v for k,v in r.items() if k!="forecasts"}
                entry=dict(folder=str(folder.relative_to(ROOT)),role=role,side=seat,seed=seed,opening=opening,
                           ply=ply,actions=actions,digest=row["digest"],rootCount=len(row["roots"]),elapsed=elapsed,search=evidence)
                samples.append(entry)
                stats[r["reason"]]+=1
                if r["changed"]:
                    chosen[seat].append(entry)
                    opens.add(digest(opening));used.add(seed)
                    break
        if min(map(len,chosen.values()))==8:break
    n=min(map(len,chosen.values()))
    balanced=[chosen[seat][i] for i in range(n) for seat in ("white","black")]
    save(OUT/"selection.json",dict(availableFrozenSeats=len(pool),stats=stats,changed={s:len(v) for s,v in chosen.items()},
         supplyPass=n>=4,registered=balanced if n>=4 else [],observations=samples,
         exclusions={str(f.relative_to(ROOT)):sha(f) for f in files}))
    print("Selected",len(balanced),"balanced changed origins from",len(samples),"choices;",dict(stats),flush=True)


def register():
    selection=read(OUT/"selection.json")
    if not selection["supplyPass"]:return
    d=read(DESIGN);filename=ROOT/"benchmarks/plans"/(d["branchId"]+".json")
    assert not filename.exists()
    template=read(ROOT/"benchmarks/plans/sketch5-full-menu-release-2026-11-17-v1.json")
    p={k:template[k] for k in ("python","payload","nativePython","resources","rosterPlan","branchWallSeconds",
                               "wallSeconds","opponents","maxSuffixPlies","runner")}
    rem={k:v for k,v in template["remoteHashes"].items() if k.endswith(("manifest.json","fogitos-v5.zip"))}
    records=[]
    for e in selection["registered"]:
        folder=ROOT/e["folder"];spec=dict(read(folder/"spec.json"),color=e["side"])
        frames=read(folder/"replay.json")["frames"]
        assert spec["seed"]==e["seed"] and frames[e["ply"]+1]["move"]==e["actions"][0]
        found=(e["ply"],*e["actions"],dict(traceRole=e["role"],logDigest=e["digest"],roots=e["rootCount"]))
        records.append((folder,spec,e["opening"].split(),frames,found))
        for k in (".jsonl",".launch.json"):
            file=folder/(e["role"]+k);rem[str(file.relative_to(ROOT))]=sha(file)
    orig=str((OUT/"origins").relative_to(ROOT))
    cases=export(dict(origins=orig),records,rem)
    jobs=[dict(parent=c["index"],opponent=op,repeat=rep,action=a,seed=855177000+128*c["index"]+16*oi+2*rep)
          for c in cases.values() for oi,op in enumerate(p["opponents"]) for rep in (0,1) for a in (0,1)]
    seeds={j["seed"] for j in jobs}
    for path in (ROOT/"benchmarks/plans").glob("*.json"):
        if "855177" in path.read_text():
            x=read(path)
            if isinstance(x,dict):assert not any(isinstance(j,dict) and j.get("seed") in seeds for j in x.get("jobs",[]))
    random.Random(855177).shuffle(jobs)
    pilot=[next(j for j in jobs if j["parent"]==j["repeat"]==0 and j["opponent"]==op and j["action"]==a)
           for op in p["opponents"] for a in (0,1)]
    pins={k:v for k,v in template["hashes"].items() if Path(k).parts[0] in ("research","vendor","scripts","benchmarks")}
    files=[DESIGN,Path(__file__).resolve(),OUT/"selection.json",OUT/"mechanics.json",OUT/"pins.json",
           HERE/"first_reply.py",HERE/"first_reply.hpp",HERE/"first_reply_study.py",*(OUT/"origins").rglob("*.json")]
    pins.update({str(f.relative_to(ROOT)):sha(f) for f in files})
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    p.update(id=d["branchId"],output="results/"+d["branchId"],cases=cases,hashes=pins,remoteHashes=rem,
             jobs=[dict(index=i,**j) for i,j in enumerate(pilot+[j for j in jobs if j not in pilot])],
             discovery=orig,seedBase=855177000,repeats=2,registeredAt=datetime.now(timezone.utc).isoformat(),
             design=str(DESIGN.relative_to(ROOT)))
    save(filename,p)
    print(len(jobs),"registered terminal continuations",flush=True)


if __name__=="__main__":
    with compute_slot("seal disjoint private first-reply disagreements for terminal matches"):
        select()
        register()

