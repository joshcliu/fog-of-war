"""Create outcome-blind, clock-identical, distinct-history interventions from archived search."""
from collections import Counter
from hashlib import sha256
from itertools import combinations,islice
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import export, packets
from benchmarks.contextual_search.hidden_twins import first_return
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha
from referee import fow_moves


def main():
    tag=Path(__file__).with_name("twin_advantage_design.json")
    design=read(tag);template=read(ROOT/design["template"])
    archive=read(ROOT/design["source"])
    out=ROOT/design["origins"];dest=ROOT/"benchmarks/plans"/(design["id"]+".json")
    assert not dest.exists() and not out.exists()
    out.mkdir()
    openings={v["opening"] for v in template["cases"].values()}
    seeds={v["originSeed"] for v in template["cases"].values()}
    sources={};selected=[];counts=Counter();colors=Counter()
    for key,records in sorted(archive.items(),key=lambda a:sha256((design["id"]+a[0]).encode()).digest()):
        for a,b in combinations(records,2):
            if a["side"]!=b["side"] or a["source"]!=b["source"] or a["parent"]!=b["parent"]:continue
            side=a["side"]
            if colors[side]>=design["maximumFamilies"]//2 or a["seed"] in seeds:continue
            if a["clock"][int(side=="black")]!=b["clock"][int(side=="black")]:continue
            counts["sameClockPairs"]+=1
            study=a["source"]
            if study not in sources:sources[study]=read(ROOT/f"benchmarks/plans/{study}.json")
            old=sources[study];c=old["cases"][str(a["parent"])]
            prefix=read(ROOT/old["discovery"]/c["id"]/"prefix.json")
            opening=sha256(" ".join(e["move"] for e in prefix[:8]).encode()).hexdigest()
            if opening in openings:continue
            folders=[ROOT/old["output"]/f"branch-{r['index']:04d}" for r in (a,b)]
            if any(not (f/side/"private-rpc.jsonl").is_file() for f in folders):continue
            rows=[first_return(f,c) for f in folders]
            if any(v is None for v in rows):continue
            x,y=rows
            if x["views"]!=y["views"] or x["menu"]!=y["menu"] or x["clock"]!=y["clock"]:continue
            jobs=[old["jobs"][r["index"]] for r in (a,b)]
            if jobs[0]["action"]!=jobs[1]["action"]:continue
            assert all(j["index"]==r["index"] for j,r in zip(jobs,(a,b)))
            moves=[x["move"],y["move"] if y["move"]!=x["move"] else x["rival"]]
            choice=dict(study=study,parent=a["parent"],firstAction=jobs[0]["action"],
                 branches=[a["index"],b["index"]],native=[x["move"],y["move"]],actions=moves,
                 views=[x["views"],y["views"]],opening=opening,seed=a["seed"],side=side,history=key)
            selected.append(choice);seeds.add(a["seed"]);openings.add(opening);colors[side]+=1
            break
        if len(selected)==design["maximumFamilies"]:break
    save(out/"selection.json",selected)
    save(out/"admission.json",dict(families=len(selected),byColor=colors,counts=counts,
                                    distinctProposals=sum(f["native"][0]!=f["native"][1] for f in selected)))
    if len(selected)<design["minimumFamilies"] or min(colors.get(s,0) for s in ("white","black"))<design["minimumPerColor"]:
        print("insufficient eligible private-history families",len(selected),colors);return
    cases=export(out,selected,sources)
    for f,pair in enumerate(selected):
        twins=[cases[str(2*f+i)] for i in range(2)]
        evidence=[]
        for c in twins:
            c["actions"]=pair["actions"];c["rootSeconds"]=twins[0]["rootSeconds"]
            b,_,_,private=position(dict(discovery=design["origins"]),c)
            assert set(c["actions"])<={m.uci() for m in fow_moves(b)}
            focal=c["side"];other="white" if focal=="black" else "black"
            evidence.append((private[focal],private[other]["ownMoves"],b.board_fen()))
        assert evidence[0][0]==evidence[1][0] and evidence[0][1]!=evidence[1][1] and evidence[0][2]!=evidence[1][2]
    save(out/"cases.json",cases)
    plan={k:template[k] for k in ("python","nativePython","payload","rosterPlan","resourceProfile","wallSeconds",
                                   "branchWallSeconds","gpus","opponents","maxSuffixPlies","remoteHashes","runner")}
    plan.update(id=design["id"],output="results/"+design["id"],discovery=design["origins"],cases=cases,
                design=str(tag.relative_to(ROOT)),seedBase=design["seedBase"],resources=design["resources"],repeats=2)
    js=[]
    for c in cases.values():
        for oi,op in enumerate(plan["opponents"]):
            for rep in (0,1):
                for action in (0,1):
                    js.append(dict(parent=c["index"],repeat=rep,opponent=op,action=action,
                                   seed=plan["seedBase"]+32*c["family"]+8*oi+2*rep))
    random.Random(plan["seedBase"]).shuffle(js)
    pilots=[]
    for side,op in (("white","release"),("black","misty-resolve")):
        parent=next(c["index"] for c in cases.values() if c["side"]==side)
        pilots+=sorted((j for j in js if j["parent"]==parent and j["repeat"]==0 and j["opponent"]==op),key=lambda j:j["action"])
    assert len(pilots)==4 and len(js)==16*len(selected)
    plan["jobs"]=[dict(index=i,**j) for i,j in enumerate(pilots+[j for j in js if j not in pilots])]
    pins={k:v for k,v in template["hashes"].items() if k.startswith(("benchmarks/","research/","scripts/","vendor/"))}
    allocator="benchmarks/misty_issue_combination/parallel_remainder.py"
    assert pins[allocator]=="a12f21af3cf37c078805480ecddc091e772288074c226f54f41b3b8a2375d747"
    pins[allocator]=sha(ROOT/allocator)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    files=[tag,Path(__file__),ROOT/design["source"],ROOT/design["template"],ROOT/"benchmarks/full_belief/inventory_twins.py",*out.rglob("*.json")]
    plan["hashes"]={**pins,**{str(path.relative_to(ROOT)):sha(path) for path in files}}
    save(dest,plan)
    print(len(selected),colors,len(js),dest)


if __name__=="__main__":
    with compute_slot("register distinct hidden-history interventions with shared decisions"):main()
