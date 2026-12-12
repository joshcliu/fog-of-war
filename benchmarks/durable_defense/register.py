"""Register privately triggered factual positions and both potential actions before simulating."""
import json
import random
import sys
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.durable_defense.policy import pair
from benchmarks.submission_composition.study import read, save, sha

JOB = "sketch5-durable-defense-returns-2026-11-15-v1"
BASE = "results/local-durable-defense-positions-2026-11-15-v1"
COHORTS = ["sketch5-private-danger-origins-2026-11-14-v1", "sketch5-slider-rays-origins-2026-11-14-rc1",
           "sketch5-promotion-edge-origins-2026-11-14-rc1"]
TEMPLATE = "benchmarks/plans/sketch5-king-privacy-returns-2026-11-15-v1.json"
DESIGN = ("At most once per game, take the first private warning from ply 16 onward with >=15s, "
          "4–32 distinct private roots, a full matching guard and a strictly less immediately exposed action within 0.2 of "
          "the best native value. Compare original, lowest risk in band, two-second durable reply policy and an independent "
          "ordinary native second look restricted to these same two actions. Enumerate all enemy replies and our following "
          "moves per complete world pair, share moves across matching simulated private views/menus. Use material "
          "0.65*tanh(advantage/8) at live leaves and +/-1 or 0 at detected endings, ignoring unknown pre-root repetitions. "
          "Switch only with >=4 paired worlds and advantage >=0.05, within two seconds. Choose up to two cases per "
          "cohort/color by salted hash, unique opponent/seed. Require at least eight families and every cohort represented. "
          "Use two seeds and two defenders, 180+2, same historical move charge plus two seconds in every arm. Selectors "
          "freeze before outcomes. Require actual terminal results, positive family-resampled lower 95% bound for tactical "
          "policy versus each of three comparators separately for both opponents, and no clock/integrity failures before a "
          "full-game candidate. Outcomes estimate only the consequential choice in these selected situations.")

def main():
    base = ROOT/BASE
    base.mkdir(exist_ok=False)
    t = read(ROOT/TEMPLATE)
    h = {k:v for k,v in t["hashes"].items() if k.endswith(".py") or k==t["rosterPlan"]}
    for name in ("policy.py","register.py","choose_moves.py","review.py"):
        path = "benchmarks/durable_defense/"+name
        h[path] = sha(ROOT/path)
    remote = {k:v for k,v in t["remoteHashes"].items() if k.startswith(t["payload"]+"/") or "installation-manifest" in k}
    save(base/"design.json", dict(design=DESIGN, cohorts=COHORTS, seedBase=121205100, hashes=h))
    h[BASE+"/design.json"]=sha(base/"design.json")
    pool = []
    for cohort in COHORTS:
        source = ROOT/"results"/cohort/"protocol.json"
        p = read(source)
        assert p["archiveSha256"] == "55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"
        remote[str(source.relative_to(ROOT))] = sha(source)
        for spec in p["games"]:
            if spec["stage"] != "population":
                continue
            folder = ROOT/p["output"]/spec["id"]/"game"
            with (folder/"candidate.jsonl").open() as f:
                for row in map(json.loads, f):
                    actions = pair(row)
                    if actions:
                        pool.append(dict(actions=actions, ply=row["ply"], cohort=cohort, side=spec["color"],
                                         folder=str(folder.relative_to(ROOT)), originSeed=spec["seed"],
                                         originGame=spec["id"], originOpponent=spec["opponent"]))
                        break
    families=set()
    cells=Counter()
    selected=[]
    for r in sorted(pool,key=lambda r:sha256(("durable-v1|"+r["cohort"]+"|"+r["originGame"]).encode()).digest()):
        cell=(r["cohort"],r["side"])
        family=r["originSeed"],r["originOpponent"]
        if cells[cell]<2 and family not in families:
            selected.append(r)
            cells[cell]+=1
            families.add(family)
    save(base/"selection.json", dict(offers=pool,selected=selected))
    print("Eligible",len(pool),"selected",len(selected),dict(cells),flush=True)
    if len(selected)<8 or len({r["cohort"] for r in selected})<3:
        return
    h[BASE+"/selection.json"]=sha(base/"selection.json")
    cases,jobs={},[]
    for i,r in enumerate(selected):
        folder=ROOT/r["folder"]
        for n in ("replay.json","candidate.jsonl","audit.json"):
            remote[r["folder"]+"/"+n] = sha(folder/n)
        frames=read(folder/"replay.json")["frames"]
        ply=r["ply"]
        def elapsed(j):
            return frames[j]["clocks"][j%2]+2.-frames[j+1]["clocks"][j%2]
        ident=f"parent-{i:03d}"
        out=base/ident
        prefix=[dict(move=frames[j+1]["move"],elapsed=elapsed(j)) for j in range(ply)]
        save(out/"prefix.json",prefix)
        for seat,side in enumerate(("white","black")):
            save(out/(side+"-private.json"),dict(side=side, observations=[f[side] for f in frames[:ply+1]],
                 ownMoves={str(j):prefix[j]["move"] for j in range(seat,ply,2)},clock=frames[ply]["clocks"][seat]))
        assert frames[ply+1]["move"]==r["actions"][0]
        cases[str(i)] = dict(**r,index=i,id=ident,rootSeconds=elapsed(ply)+2)
        position(dict(discovery=BASE),cases[str(i)])
        for f in out.iterdir():
            h[str(f.relative_to(ROOT))]=sha(f)
        for rep in range(2):
            for opp in ("release","misty-resolve"):
                for arm in (0,1):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opp,action=arm,seed=121205100+16*i+4*rep))
    random.Random(121205099).shuffle(jobs)
    for i,j in enumerate(jobs):
        j["index"]=i
    plan={k:t[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds",
                            "wallSeconds","resourceProfile","gpus","runner","resources")}
    plan.update(id=JOB,output="results/"+JOB,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
                design=DESIGN,discovery=BASE,hashes=h,remoteHashes=remote,cases=cases,jobs=jobs,diagnosticOnly=True)
    save(ROOT/"benchmarks/plans"/(JOB+".json"),plan)


if __name__=="__main__":
    with compute_slot("outcome-blind durable defense position registration"):
        main()
