"""Read the actual v5 private equilibrium search reached after each paired first move."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def reached(path,case,first,initial):
    wire=path/case["side"]/"private-rpc.jsonl"
    # Only the first two actions and our own third-ply decision may enter the estimate.
    with (path/"moves.jsonl").open() as f:
        line=[json.loads(s)["move"] for _,s in zip(range(3),f)]
    assert line[0]==first
    focal=case["side"]=="white"
    if len(line)<3:
        b=FowBoard();reps=Counter([position_key(b)])
        for name in initial+line:
            b.push_uci(name);reps[position_key(b)]+=1
        end=outcome(b,reps)
        assert end is not None
        points={"1-0":float(focal),"0-1":float(not focal),"1/2-1/2":.5}[end[0]]
        return dict(value=points,status="terminal")
    with wire.open() as f:
        for item in map(json.loads,f):
            if item["direction"]!="output" or not isinstance(item["value"],dict):continue
            reply=item["value"]
            row=reply.get("row",{})
            if row.get("ply")!=case["ply"]+2:continue
            name=line[2]
            assert reply["move"]==row["move"]==name
            guard=row.get("kingGuard") or {}
            if row.get("source")!="search" or row.get("error") or not guard.get("completed") or name not in guard["values"]:
                return dict(value=None,status="unavailable")
            assert guard["digest"]==row["digest"] and guard["endpoint"]==row["endpoint"]
            value=guard["values"][name]
            assert -1.000001<=value<=1.000001
            return dict(value=(1.+value)/2,status="native",move=name,iterations=row["iterations"],
                        sampled=len(row["roots"]),worlds=row["currentWorlds"])
    raise ValueError(f"Missing recorded player decision in {path}")


def main():
    design=read(Path(__file__).with_name("reply_value_oracle_design.json"))
    src=ROOT/"results"/design["id"]
    result_dir=ROOT/"results/local-reached-search-values-2026-11-18-v1"
    result_dir.mkdir(exist_ok=False)
    pair_keys={}
    pins={}
    for tag in design["sources"]:
        p=read(ROOT/f"benchmarks/plans/{tag}.json")
        for j in p["jobs"]:
            c=p["cases"][str(j["parent"])]
            game=ROOT/p["output"]/f"branch-{j['index']:04d}"
            prefix=ROOT/p["discovery"]/c["id"]/"prefix.json"
            paths=[game/"moves.jsonl",game/c["side"]/"private-rpc.jsonl",prefix]
            pins.update({str(f.relative_to(ROOT)):sha(f) for f in paths})
            initial=[m["move"] for m in read(prefix)]
            pair_keys[c["originSeed"],j["opponent"],j["repeat"],j["action"]]=reached(game,c,c["actions"][j["action"]],initial)
    frozen=read(src/"forecasts.json")
    comparisons=[]
    for r in frozen:
        key=(r["seed"],r["op"],r["repeat"])
        base=int(r["allRoots"][1]-r["allRoots"][0]>.03)
        row=dict(seed=r["seed"],op=r["op"],repeat=r["repeat"],source=r["group"],native=0,
                 model=base,oracleLeaf=int(r["knowBoth"][1]-r["knowBoth"][0]>.03))
        for arm,rep in (("reached",r["repeat"]),("independent",1-r["repeat"])):
            obs=[pair_keys[r["seed"],r["op"],rep,i] for i in (0,1)]
            row[arm+"Receipts"]=obs
            row[arm]=base if any(t["value"] is None for t in obs) else int(obs[1]["value"]-obs[0]["value"]>.03)
        comparisons.append(row)
    save(result_dir/"choices.json",comparisons)
    # Join terminal returns after freezing all choices, including missing-data actions.
    old=read(src/"review.json")
    assert old["forecasts"]==sha(src/"forecasts.json")
    returns={(r["seed"],r["opponent"],f["repeat"]):r["points"] for r,f in zip(old["cases"],frozen,strict=True)
             if f["seed"]==r["seed"] and f["op"]==r["opponent"]}
    assert len(returns)==len(comparisons)
    arms=("native","model","oracleLeaf","reached","independent")
    groups=defaultdict(Counter);deltas=defaultdict(lambda:defaultdict(list))
    for row in comparisons:
        points=returns[row["seed"],row["op"],row["repeat"]]
        for arm in arms:
            groups[row["source"]+"/"+row["op"]][arm]+=points[row[arm]]
            deltas[arm][row["seed"]].append(points[row[arm]]-points[row["model"]])
    bands={}
    for arm in arms:
        vals=np.array([np.mean(g) for g in deltas[arm].values()])
        bands[arm]=np.quantile(np.random.default_rng(1811593).choice(vals,(20000,len(vals))).mean(1),[.025,.975]).tolist()
    out=dict(method="Postgame developmental comparison; unavailable on the first move. Same >0.03 point margin and unconditional-model fallback. Other seed's reached native value controls for independent play.",groups=groups,
             pairedGain95=bands,branches=len(pair_keys),pairs=len(comparisons),status=dict(Counter(r["status"] for r in pair_keys.values())),
             usablePairs=sum(all(t["value"] is not None for t in r["reachedReceipts"]) for r in comparisons),
             choices=sha(result_dir/"choices.json"),previous=sha(src/"review.json"),code=sha(Path(__file__)))
    save(result_dir/"pins.json",pins)
    save(result_dir/"review.json",out)
    print(json.dumps(out))


if __name__=="__main__":
    with compute_slot("compare genuine private search values after the counterfactual replies"):main()
