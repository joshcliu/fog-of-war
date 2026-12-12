"""Freeze prospective matched first moves and independent clocks for two continuers."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json,random,sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha

DESIGN=Path(__file__).with_name("continuation_crossover.json")


def eligible(folder):
    for r in map(json.loads,(folder/"opponent.jsonl").read_text().splitlines()):
        ply=r["ply"];guard=r.get("kingGuard") or {}; values=guard.get("values",{})
        m=r["move"];n=guard.get("worlds",0)
        if (not 24<=ply<=56 or r["source"]!="search" or not r["currentWorlds"] or r["error"]
                or not guard.get("completed") or guard.get("endpoint")!=ply or guard.get("digest")!=r["digest"]
                or m not in values or not n or guard["counts"][m][0]!=n):
            continue
        alt=sorted((a for a in values if m!=a and guard["counts"][a][0]==n and values[a]>=values[m]-.20),
                   key=lambda a:(-values[a],a))
        if alt:
            return ply,[m,alt[0]],[values[m],values[alt[0]]]


def main():
    d=read(DESIGN); base=read(ROOT/"benchmarks/plans/sketch5-displaced-policy-returns-2026-11-18-v1.json")
    out=ROOT/"results/local-continuation-crossover-origins-2026-11-18-v1"
    plan={k:base[k] for k in ("python","nativePython","payload","rosterPlan","opponents","branchWallSeconds","maxSuffixPlies")}
    runfile="benchmarks/scouting_value/continuation_crossover.py"
    plan.update(id=d["id"],output="results/"+d["id"],discovery=str(out.relative_to(ROOT)),method=d,
                runner=runfile,resources=d["resources"],tacticalPayload=d["tacticalPayload"])
    candidates=read(ROOT/d["source"])
    def folder(r):
        return next((ROOT/k).parent for k in r["pins"] if k.endswith("/replay.json"))
    def order(r):
        return sha256((d["id"]+str(folder(r).relative_to(ROOT))).encode()).hexdigest()
    colors=Counter(); seeds=set(); openings=set(); selected=[]
    for row in sorted(candidates,key=order):
        here=folder(row); spec=read(here/"spec.json")
        side="black" if spec["color"]=="white" else "white"
        if colors[side]>=d["maximumFamilies"]//2 or row["opening"] in openings or spec["seed"] in seeds:
            continue
        assert sha(here/"opponent.jsonl")==row["pins"][str((here/"opponent.jsonl").relative_to(ROOT))]
        e=eligible(here)
        if e is None:continue
        ply,moves,values=e
        selected.append(dict(originGame=spec["id"],originSeed=spec["seed"],side=side,ply=ply,
                             opening=row["opening"],folder=str(here.relative_to(ROOT)),actions=moves,values=values))
        seeds.add(spec["seed"]);openings.add(row["opening"]);colors[side]+=1
        if len(selected)==d["maximumFamilies"]:break
    assert len(selected)==d["maximumFamilies"] and colors["white"]==colors["black"]
    save(out/"selection.json",selected)
    cases={}
    for i,c in enumerate(selected):
        src=ROOT/c["folder"];t=c["ply"];name=f"origin-{i:03d}"
        frames=read(src/"replay.json")["frames"][:t+2]
        assert frames[-1]["move"]==c["actions"][0]
        def charge(j): return frames[j]["clocks"][j%2]+2.-frames[j+1]["clocks"][j%2]
        prefix=[dict(move=frames[j+1]["move"],elapsed=charge(j)) for j in range(t)]
        save(out/name/"prefix.json",prefix)
        for seat,side in enumerate(("white","black")):
            save(out/name/(side+"-private.json"),dict(side=side,observations=[f[side] for f in frames[:-1]],
                 ownMoves={str(j):prefix[j]["move"] for j in range(seat,t,2)},clock=frames[t]["clocks"][seat]))
        case=dict(c,id=name,index=i,rootSeconds=charge(t))
        b,_,clocks,_=position(plan,case)
        assert set(c["actions"]).issubset(m.uci() for m in b.generate_pseudo_legal_moves()) and 0<=charge(t)<clocks[t%2]
        cases[str(i)]=case
    jobs=[]
    for i,c in enumerate(selected):
        for k,op in enumerate(plan["opponents"]):
            for repeat in (0,1):
                for mover in ("release","threat"):
                    for a in (0,1):
                        jobs.append(dict(parent=i,action=a,opponent=op,continuer=mover,repeat=repeat,
                                         seed=d["seedBase"]+32*i+8*k+2*repeat))
    random.Random(d["seedBase"]).shuffle(jobs)
    pilots=[]
    for s,op in zip(("white","black"),plan["opponents"]):
        i=next(i for i,c in enumerate(selected) if c["side"]==s)
        pilots.extend(j for j in jobs if j["parent"]==i and j["opponent"]==op and j["repeat"]==0)
    assert len(pilots)==8 and len(jobs)==256
    pins={k:v for k,v in base["hashes"].items() if k.startswith(("benchmarks/","research/","scripts/","vendor/"))}
    for f in (DESIGN,Path(__file__).resolve(),ROOT/runfile,*out.rglob("*.json")):
        pins[str(f.relative_to(ROOT))]=sha(f)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    remote={k:v for k,v in base["remoteHashes"].items() if "installation-manifest" in k or k.startswith(plan["payload"]+"/")}
    manifest=ROOT/plan["tacticalPayload"]/"package-manifest.json"
    assert read(manifest)["candidate"]==d["tacticalLabel"]
    remote[str(manifest.relative_to(ROOT))]=sha(manifest)
    plan.update(cases=cases,jobs=[dict(index=i,**j) for i,j in enumerate(pilots+[j for j in jobs if j not in pilots])],
                pilots=list(range(len(pilots))),hashes=pins,remoteHashes=remote)
    save(ROOT/"benchmarks/plans"/(d["id"]+".json"),plan)
    print(len(cases),"families",colors,len(jobs),"branches",len(pins),"upload pins")


if __name__=="__main__":
    with compute_slot("Register side-balanced crossover search origins"):
        main()
