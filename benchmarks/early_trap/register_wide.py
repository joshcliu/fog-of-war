"""Write matched branch requests after the new policy's private choices are sealed."""
from pathlib import Path
from datetime import datetime,timezone
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha

def register(path):
    prior=read(path)
    s=ROOT/prior["output"]/"selection.json"
    selected=read(s)["selected"]
    if not selected:
        print("No new decisions for continuation games")
        return
    t=read(ROOT/prior["template"])
    home=ROOT/prior["discovery"]
    home.mkdir(exist_ok=False)
    hashes={k:v for k,v in t["hashes"].items() if k.endswith(".py") or k==t["rosterPlan"]}
    hashes.update(prior["hashes"])
    remote={k:v for k,v in t["remoteHashes"].items() if k.startswith(t["payload"]+"/") or "installation-manifest" in k}
    remote[str(s.relative_to(ROOT))]=sha(s)
    hashes[str(path.relative_to(ROOT))]=sha(path)
    cases,jobs={},[]
    for i,record in enumerate(selected):
        g=record["game"]
        ply=record["ply"]
        fol=g["folder"]
        for name in ("replay.json","opponent.jsonl","audit.json","commands.json","opponent.launch.json"):
            key=fol+"/"+name
            assert sha(ROOT/key)==prior["remoteHashes"][key]
            remote[key]=prior["remoteHashes"][key]
        frames=read(ROOT/fol/"replay.json")["frames"]
        assert frames[ply+1]["move"]==record["actions"][0]
        def elapsed(j):
            return frames[j]["clocks"][j%2]+2.-frames[j+1]["clocks"][j%2]
        ident=f"parent-{i:03d}"
        folder=home/ident
        prefix=[dict(move=frames[j+1]["move"],elapsed=elapsed(j)) for j in range(ply)]
        save(folder/"prefix.json",prefix)
        for seat,side in enumerate(("white","black")):
            save(folder/(side+"-private.json"),dict(side=side,observations=[f[side] for f in frames[:ply+1]],
                 ownMoves={str(j):prefix[j]["move"] for j in range(seat,ply,2)},clock=frames[ply]["clocks"][seat]))
        cases[str(i)]=dict(index=i,id=ident,side=g["side"],originGame=g["cohort"]+"/"+g["id"],
            originSeed=g["seed"],originOpponent=g["cohort"],ply=ply,actions=record["actions"],folder=fol,
            rootSeconds=elapsed(ply)+.12)
        position(prior,cases[str(i)])
        for f in folder.iterdir():hashes[str(f.relative_to(ROOT))]=sha(f)
        for rep in range(2):
            for opponent in ("release","misty-resolve"):
                for action in (0,1):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opponent,action=action,seed=121230100+16*i+4*rep))
    random.Random(121230099).shuffle(jobs)
    for i,j in enumerate(jobs):j["index"]=i
    job=prior["returnsId"]
    plan={k:t[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds",
                           "wallSeconds","resourceProfile","gpus","runner","resources")}
    plan.update(id=job,output="results/"+job,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
        design=prior["returnsDesign"],discovery=prior["discovery"],hashes=hashes,remoteHashes=remote,cases=cases,
        jobs=jobs,diagnosticOnly=True)
    save(ROOT/"benchmarks/plans"/(job+".json"),plan)
    print("Sealed",len(cases),"origin families;",len(jobs),"branches.")

if __name__=="__main__":
    with compute_slot("register matched continuations of novel full-menu defenses"):
        register(Path(sys.argv[1]).resolve())
