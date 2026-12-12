"""Train on old paired outcomes and lock choices without accessing the new branch results."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.branch_iteration.private_set_study import training_root,trace
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.contextual_search.advantage_policy import OUT, ARMS, choose, evidence, fit, private_options
from benchmarks.contextual_search.advantage_oracle import verify

PLAN=ROOT/"benchmarks/plans/private-followup-advantage-2026-11-16-v1.json"
BASE=ROOT/"results"
RANK=ROOT/"benchmarks/plans/local-private-set-ranker-2026-11-16-v1.json"
FRESH="sketch5-population-planner-returns-2026-11-16-v1"
ENSEMBLE="sketch5-native-ensemble-returns-2026-11-16-v1"


@lru_cache(maxsize=None)
def protocol(name):
    return read(BASE/name/"protocol.json")


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def private_record(rpc,ply):
    for direction,p in packets(rpc):
        if direction=="output" and "row" in p:
            assert p["ply"]==ply
            return p
    raise ValueError("native search missing from selected private transcript")


def sources(name,c,root):
    if name==FRESH:
        spec_path=read(ROOT/"benchmarks/plans/local-native-planner-agreement-2026-11-16-v1.json")["fresh"][0]
        spec=next(r["spec"] for r in read(ROOT/spec_path) if r["spec"]["id"]==c["id"])
        f=ROOT/spec["directory"]/"opponent.jsonl"
        return trace(f,c["ply"]),f
    if name==ENSEMBLE:
        item=read(root.parent/"selection.json")[c["index"]]
        rpc=BASE/item["study"]/f"branch-{item['jobs'][0]:04d}"/c["side"]
        return private_record(rpc,c["ply"])["row"],rpc/"private-rpc.jsonl"
    return training_root(name,protocol(name),c,root)


def collect(row):
    name,idx=row
    p=protocol(name)
    c=p["cases"][str(idx)]
    origin=ROOT/p["discovery"]/c["id"]
    hist=read(origin/(c["side"]+"-private.json"))
    record,path=sources(name,c,origin)
    if not record or record.get("error") or record["source"] not in ("search","search_checkpoint") or not record.get("roots"):
        return None,"no searched roots"
    public=c["actions"]
    features,raw=evidence(record,hist["observations"][-1],c["side"]=="white",public)
    native=record["move"]
    if len(features)<2 or native not in features:
        return None,"missing native pair"
    cells=defaultdict(dict)
    hashes={}
    for j in p["jobs"]:
        if j["parent"]!=idx or c["actions"][j["action"]] not in features:
            continue
        f=BASE/name/f"branch-{j['index']:04d}"/"result.json"
        r=read(f)
        assert r["job"]==j
        if r["status"]!="complete":
            return None,"incomplete prior return"
        a=c["actions"][j["action"]]
        cell=cells[(j["opponent"],j["repeat"],j["seed"])]
        assert a not in cell
        cell[a]={ ".5":.5,"1/2-1/2":.5,"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black")}[r["result"]]
        hashes[str(f.relative_to(ROOT))]=sha(f)
    if not cells or any(set(cell)!=set(features) for cell in cells.values()):
        return None,"unmatched historical seeds"
    opponents=sorted({op for op,_,_ in cells})
    points={a:float(np.mean([np.mean([cell[a] for (d,_,_),cell in cells.items() if d==op]) for op in opponents])) for a in features}
    return dict(study=name,id=c["id"],native=native,points=points,features=features,raw=raw,
                receipts=hashes,trace=str(path.relative_to(ROOT)),traceHash=sha(path),historyHash=sha(origin/(c["side"]+"-private.json"))),None


def catalogue(forks):
    old=read(BASE/"local-private-set-ranker-2026-11-16-v1/training-rows.json")
    names=[*read(RANK)["training"],FRESH,ENSEMBLE]
    approved={(row["study"],row["id"]) for row in old}
    # Connected opening/seed components prevent indirect leakage via a shared seed.
    parents={}
    def component(k):
        parents.setdefault(k,k)
        while parents[k]!=k:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k
    def link(seed,opening):
        a,b=component("s/"+str(seed)),component("o/"+opening)
        parents[max(a,b)]=min(a,b)
    def opening(prefix):
        return sha256(" ".join(x["move"] for x in prefix[:8]).encode()).hexdigest()
    held=[]
    for c in forks["cases"].values():
        key=opening(read(ROOT/forks["discovery"]/c["id"]/"prefix.json"))
        assert key==c["opening"]
        link(c["originSeed"],key)
        held.append("o/"+key)
    specs=[]
    excluded=Counter()
    for name in names:
        p=protocol(name)
        for c in p["cases"].values():
            if name not in (FRESH,ENSEMBLE) and (name,c["id"]) not in approved:
                excluded["outside previous private trace inventory"]+=1
                continue
            origin=ROOT/p["discovery"]/c["id"]
            prefix=read(origin/"prefix.json")
            if len(prefix)<8:
                excluded["short stem"]+=1
                continue
            k=opening(prefix)
            seed=c.get("originSeed",c.get("seed"))
            assert seed is not None
            link(seed,k)
            h=read(origin/(c["side"]+"-private.json"))
            specs.append((name,c["index"],"o/"+k,digest([c["side"],h["observations"],h["ownMoves"]])))
    reserved={component(k) for k in held}
    identities=set()
    jobs=[]
    for name,index,k,identity in specs:
        if component(k) in reserved or identity in identities:
            excluded["held family or duplicate private history"]+=1
            continue
        identities.add(identity)
        jobs.append((name,index,component(k)))
    return jobs,excluded


def score_forks(plan,models):
    root=ROOT/plan["discovery"]
    selected=read(root/"selection.json")
    decisions=[]
    for c in plan["cases"].values():
        start=time.monotonic()
        s=selected[c["family"]]
        j=s["branches"][c["variant"]]
        rpc=BASE/s["study"]/f"branch-{j:04d}"/c["side"]
        packet=private_record(rpc,c["ply"])
        record=packet["row"]
        recorded=read(root/c["id"]/(c["side"]+"-private.json"))["observations"][-1]
        assert recorded==packet["observation"] and c["native"]==record["move"]
        live=private_options(record,packet["legal"])
        tested=c["actions"]
        assert set(tested)<=set(packet["legal"])
        features,raw=evidence(record,recorded,c["side"]=="white",sorted(set(live+tested)))
        decisions.append(dict(id=c["id"],index=c["index"],family=c["family"],native=c["native"],
                 testMenu=tested,ownMenu=live,restricted={k:choose(w,features,tested,c["native"]) for k,w in models.items()},
                 own={k:choose(w,features,live,c["native"]) for k,w in models.items()},
                 features=features,raw=raw,seconds=time.monotonic()-start,trace=str((rpc/"private-rpc.jsonl").relative_to(ROOT)),
                 traceHash=sha(rpc/"private-rpc.jsonl")))
    return decisions


def main():
    plan=read(PLAN)
    forks=read(ROOT/plan["activeForks"])
    with compute_slot("qualify and train a counterfactual private follow-up policy"):
        OUT.mkdir(exist_ok=False)
        src=Path(__file__).with_name("shared_followup.cpp")
        subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",src,"-o",OUT/"followup.so"],check=True)
        fixtures=verify()
        save(OUT/"oracle.json",fixtures)
        files=[PLAN,ROOT/plan["activeForks"],src,Path(__file__),src.with_name("advantage_oracle.py"),
               src.with_name("advantage_policy.py"),src.with_name("reply_views.cpp"),src.with_name("history.cpp"),
               ROOT/"native/belief.cpp",OUT/"followup.so",ROOT/"results/local-context-reply-views-2026-11-16-v1/branch.so"]
        modelplan=read(ROOT/"benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json")
        files += [ROOT/modelplan[k] for k in ("lookup","head")]
        save(OUT/"provenance.json",{str(p.relative_to(ROOT)):sha(p) for p in files})
        jobs,excluded=catalogue(forks)
        print("Eligible historical jobs",len(jobs),flush=True)
        rows=[]
        with ProcessPoolExecutor(max_workers=6) as pool:
            for (_,_,group),(row,reason) in zip(jobs,pool.map(collect,[(n,i) for n,i,_ in jobs]),strict=True):
                if row is None:
                    excluded[reason]+=1
                else:
                    rows.append(dict(**row,group=group))
        groups=sorted({x["group"] for x in rows},key=digest)
        val=set(groups[::5])
        train=[r for r in rows if r["group"] not in val]
        valid=[r for r in rows if r["group"] in val]
        save(OUT/"training.json",dict(excluded=excluded,validationGroups=sorted(val),rows=rows))
        report=dict(trainGroups=len(groups)-len(val),validationGroups=len(val),trainOrigins=len(train),validationOrigins=len(valid),
                    totalTrainingReceipts=sum(len(r["receipts"]) for r in train),exclusions=excluded)
        if report["trainGroups"]<30 or report["validationGroups"]<8:
            save(OUT/"coverage-stop.json",report)
            print(report,flush=True)
            return
        models={k:fit(train,dim) for k,dim in ARMS.items()}
        save(OUT/"checkpoint.json",models)
        reverse=[dict(r,features=dict(reversed(list(r["features"].items())))) for r in reversed(train)]
        for arm,dim in ARMS.items():
            assert np.allclose(models[arm]["coefficients"],fit(reverse,dim)["coefficients"],atol=1e-10)
        choices=score_forks(forks,read(OUT/"checkpoint.json"))
        save(OUT/"decisions.json",choices)
        save(OUT/"seal.json",{k:sha(OUT/k) for k in ("decisions.json","checkpoint.json","training.json","oracle.json","provenance.json")})
        report["validation"]={}
        for arm in ("native",*models):
            gains=defaultdict(list)
            switches=0
            for r in valid:
                a=r["native"] if arm=="native" else choose(models[arm],r["features"],r["features"],r["native"])
                gains[r["group"]].append(r["points"][a]-r["points"][r["native"]])
                switches+=int(a!=r["native"])
            report["validation"][arm]=dict(familyMeanGain=float(np.mean([np.mean(x) for x in gains.values()])),switches=switches)
        report["prospective"]={k:dict(restrictedChanges=sum(d["restricted"][k]!=d["native"] for d in choices),
                                      ownChanges=sum(d["own"][k]!=d["native"] for d in choices),
                                      outsideSupport=sum(d["own"][k] not in d["testMenu"] for d in choices)) for k in models}
        report["decisions"]=len(choices)
        save(OUT/"qualification.json",report)
        print(json.dumps(report),flush=True)


if __name__=="__main__":
    main()
