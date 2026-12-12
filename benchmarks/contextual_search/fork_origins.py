"""Register a crossed experiment in what to do after a new private observation."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, islice
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha
from referee import fow_moves

DESIGN=ROOT/"benchmarks/plans/paired-observation-forks-2026-11-16-v1.json"


def packets(folder):
    with (folder/"private-rpc.jsonl").open() as stream:
        for line in stream:
            packet=json.loads(line)
            yield packet["direction"],packet["value"]


def next_focal(folder,ply):
    seen=[]
    for direction,p in packets(folder):
        if direction=="input" and p.get("op")=="observe":
            seen.append(p["observation"])
        if direction=="output" and "row" in p:
            assert p["ply"]==ply+2 and len(seen)==2 and seen[-1]==p["observation"]
            r=p["row"]
            if r["source"] not in ("search","search_checkpoint") or r.get("error") or not r["roots"]:
                return None
            return dict(views=seen,move=p["move"],menu=p["legal"])
    return None


def export(cases_out, selected, plans):
    cases={}
    for index,f in enumerate(selected):
        s=plans[f["study"]]
        c=s["cases"][str(f["parent"])]
        parent=ROOT/s["discovery"]/c["id"]
        for variant,branch_idx in enumerate(f["branches"]):
            branch=ROOT/s["output"]/f"branch-{branch_idx:04d}"
            with (branch/"moves.jsonl").open() as stream:
                first,reply,follow=[json.loads(l) for l in islice(stream,3)]
            assert first["move"]==c["actions"][f["firstAction"]] and follow["move"]==f["native"][variant]
            prefix=read(parent/"prefix.json")+[{k:v[k] for k in ("move","elapsed")} for v in (first,reply)]
            i=len(cases)
            item=dict(index=i,id=f"decision-{i:03d}",family=index,variant=variant,opening=f["opening"],originSeed=c["originSeed"],
                     side=c["side"],ply=c["ply"]+2,actions=sorted(f["native"]),native=f["native"][variant],rootSeconds=follow["elapsed"])
            dest=cases_out/item["id"]
            save(dest/"prefix.json",prefix)
            for si,seat in enumerate(("white","black")):
                before=read(parent/(seat+"-private.json"))
                views=list(islice((rec["observation"] for direction,rec in packets(branch/seat)
                       if direction=="input" and rec.get("op")=="observe"),2))
                assert len(views)==2
                if seat==c["side"]:
                    assert views==f["views"][variant]
                save(dest/(seat+"-private.json"),dict(side=seat,clock=reply["clocks"][si],
                       observations=before["observations"]+views,
                       ownMoves={str(j):prefix[j]["move"] for j in range(si,len(prefix),2)}))
            board,_,clocks,_=position(dict(discovery=str(cases_out.relative_to(ROOT))),item)
            assert set(item["actions"])<={m.uci() for m in fow_moves(board)}
            assert 0<=item["rootSeconds"]<clocks[int(not board.turn)]
            cases[str(i)]=item
    return cases


def main():
    design=read(DESIGN)
    out=ROOT/design["origins"]
    out.mkdir(exist_ok=False)
    counts=Counter()
    eligible=[]
    plans={}
    for study in design["sources"]:
        base=ROOT/"results"/study
        p=plans[study]=read(base/"protocol.json")
        groups=defaultdict(list)
        for j in p["jobs"]:
            groups[j["parent"],j["action"],j["opponent"]].append(j)
        for (parent,action,op),jobs in groups.items():
            c=p["cases"][str(parent)]
            prefix=read(ROOT/p["discovery"]/c["id"]/"prefix.json")
            if len(prefix)<8:
                continue
            opening=sha256(" ".join(e["move"] for e in prefix[:8]).encode()).hexdigest()
            rows=[]
            for j in sorted(jobs,key=lambda x:x["repeat"]):
                branch=base/f"branch-{j['index']:04d}"
                obs=next_focal(branch/c["side"],c["ply"])
                if obs:
                    rows.append((j["index"],obs))
            for (li,left),(ri,right) in combinations(rows,2):
                counts["compared"]+=1
                if left["views"][0]!=right["views"][0]:
                    raise ValueError("identical first move produced different immediate view")
                if left["views"][1]==right["views"][1] or left["move"]==right["move"]:
                    continue
                moves=[left["move"],right["move"]]
                if not set(moves).issubset(set(left["menu"]).intersection(right["menu"])):
                    continue
                rank=sha256(str((study,parent,action,op,li,ri)).encode()).hexdigest()
                eligible.append(dict(rank=rank,study=study,parent=parent,firstAction=action,opponent=op,
                                     branches=[li,ri],native=moves,views=[left["views"],right["views"]],
                                     side=c["side"],seed=c["originSeed"],opening=opening))
    selected=[]
    used_openings=set()
    used_seeds=set()
    colors=Counter()
    for item in sorted(eligible,key=lambda x:x["rank"]):
        if item["opening"] in used_openings or item["seed"] in used_seeds or colors[item["side"]]>=12:
            continue
        selected.append(item)
        colors[item["side"]]+=1
        used_openings.add(item["opening"])
        used_seeds.add(item["seed"])
    save(out/"selection.json",selected)
    sufficient=len(selected)>=8 and len(colors)==2
    save(out/"coverage.json",dict(compared=counts["compared"],eligible=len(eligible),pairs=len(selected),colors=colors,
                                  passed=sufficient,design=sha(DESIGN)))
    if not sufficient:
        print("Stopped at coverage gate",len(selected),dict(colors))
        return
    cases=export(out,read(out/"selection.json"),plans)
    save(out/"cases.json",cases)
    template=plans[design["sources"][-1]]
    p={k:template[k] for k in ("python","payload","nativePython","resources","rosterPlan","resourceProfile",
                "branchWallSeconds","wallSeconds","gpus","opponents","maxSuffixPlies","remoteHashes")}
    p.update(id=design["remote"],output="results/"+design["remote"],discovery=design["origins"],cases=cases,
             design=str(DESIGN.relative_to(ROOT)),seedBase=design["seedBase"],repeats=2,
             runner="benchmarks/contextual_search/fork_returns.py")
    jobs=[]
    for c in cases.values():
        for oi,op in enumerate(p["opponents"]):
            for rep in (0,1):
                seed=p["seedBase"]+32*c["family"]+8*oi+2*rep
                for action in (0,1):
                    jobs.append(dict(parent=c["index"],repeat=rep,opponent=op,action=action,seed=seed))
    random.Random(p["seedBase"]).shuffle(jobs)
    pilots=[]
    for color,op in (("white","release"),("black","misty-resolve")):
        cid=next(c["index"] for c in cases.values() if c["side"]==color)
        pilots.extend(sorted((j for j in jobs if j["parent"]==cid and j["opponent"]==op and j["repeat"]==0),key=lambda x:x["action"]))
    p["jobs"]=[dict(index=i,**j) for i,j in enumerate(pilots+[j for j in jobs if j not in pilots])]
    assert len(pilots)==4 and len(jobs)==16*len(selected)
    pins={k:v for k,v in template["hashes"].items() if k.startswith(("benchmarks/","research/","scripts/","vendor/"))}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    inputs=[DESIGN,Path(__file__),ROOT/p["runner"],ROOT/"benchmarks/plan_returns/native_ensemble_returns.py",*out.rglob("*.json")]
    p["hashes"]={**pins,**{str(f.relative_to(ROOT)):sha(f) for f in inputs}}
    save(ROOT/"benchmarks/plans"/(p["id"]+".json"),p)
    print("Registered",len(selected),"paired origins and",len(jobs),"prospective continuations",flush=True)


if __name__=="__main__":
    with compute_slot("register private forks across two real observations"):
        main()
