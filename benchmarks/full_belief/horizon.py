"""Check if future material measured in a different continuation can rank first moves."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.leaf_learning.closed_review import material


def delta(rows,a,b):
    groups=defaultdict(list)
    for r in rows:
        groups[r["seed"]].append(r["points"][r[a]]-r["points"][r[b]])
    sums=np.array([sum(v) for v in groups.values()])
    ns=np.array([len(v) for v in groups.values()])
    idx=np.random.default_rng(206111807).integers(len(ns),size=(20000,len(ns)))
    return dict(points=float(sums.sum()),rate=float(sums.sum()/ns.sum()),
                interval=np.quantile(sums[idx].sum(1)/ns[idx].sum(1),[.025,.975]).tolist())


def main():
    design=Path(__file__).with_name("horizon_design.json")
    plan=read(design); hs=plan["horizons"]
    out=ROOT/"results"/plan["id"];out.mkdir()
    observed={}; destinations={};pins={str(design.relative_to(ROOT)):sha(design)}
    for tag in plan["sources"]:
        path=ROOT/f"benchmarks/plans/{tag}.json";p=read(path);pins[str(path.relative_to(ROOT))]=sha(path)
        for j in p["jobs"]:
            c=p["cases"][str(j["parent"])];g=ROOT/p["output"]/f"branch-{j['index']:04d}"
            b=FowBoard(); counts=Counter([position_key(b)])
            initial=ROOT/p["discovery"]/c["id"]/"prefix.json"
            for line in read(initial):
                b.push_uci(line["move"]);counts[position_key(b)]+=1
            side=c["side"]=="white"
            assert b.turn==side and b.ply()==c["ply"]
            path=g/"moves.jsonl";pins[str(path.relative_to(ROOT))]=sha(path);pins[str(initial.relative_to(ROOT))]=sha(initial)
            horizons={};moves=[];end=None
            with path.open() as f:
                for i in range(1,max(hs)+1):
                    if end is None:
                        move=json.loads(next(f))["move"];moves.append(move)
                        b.push_uci(move);counts[position_key(b)]+=1
                        end=outcome(b,counts)
                    if i in hs:
                        score=.5+.45*math.tanh(material(b,side)/7) if end is None else (
                            {"1-0":float(side),"0-1":float(not side),"1/2-1/2":.5}[end[0]])
                        horizons[str(i)]=dict(value=score,terminal=end is not None,moves=moves[:])
            assert moves[0]==c["actions"][j["action"]]
            k=(c["originSeed"],j["opponent"],j["repeat"],j["action"])
            assert k not in observed
            observed[k]=horizons;destinations[k]=(g/"result.json",side)
    choices=[]
    for seed,op,t in sorted({k[:3] for k in observed}):
        row=dict(seed=seed,op=op,repeat=t,native=0)
        for h in map(str,hs):
            a,b=[observed[seed,op,1-t,arm][h] for arm in (0,1)]
            row[h]=int(b["value"]-a["value"]>.03)
            row["bothLive"+h]=not any(observed[seed,op,rep,arm][h]["terminal"] for rep in (0,1) for arm in (0,1))
            row["diverged"+h]=[observed[seed,op,0,arm][h]["moves"]!=observed[seed,op,1,arm][h]["moves"] for arm in (0,1)]
        choices.append(row)
    prior=ROOT/"results/local-reply-value-oracle-2026-11-18-v1/forecasts.json"
    fit={(r["seed"],r["op"],r["repeat"]):int(r["allRoots"][1]-r["allRoots"][0]>.03) for r in read(prior)}
    pins[str(prior.relative_to(ROOT))]=sha(prior)
    for r in choices:r["fitted"]=fit[r["seed"],r["op"],r["repeat"]]
    save(out/"sealed-choices.json",choices)
    for r in choices:
        points=[]
        for arm in (0,1):
            path,side=destinations[r["seed"],r["op"],r["repeat"],arm]
            y=read(path)
            assert y["status"]=="complete"
            pins[str(path.relative_to(ROOT))]=sha(path)
            points.append({"1-0":float(side),"0-1":float(not side),"1/2-1/2":.5}[y["result"]])
        r["points"]=points
    stats={}
    for h in map(str,hs):
        for region, rows in (("all",choices),("bothLive",[r for r in choices if r["bothLive"+h]])):
            stats[h,region]=dict(n=len(rows),families=len({r["seed"] for r in rows}),
                 points={a:sum(r["points"][r[a]] for r in rows) for a in ("native","fitted","2",h)},
                 switched=sum(r[h] for r in rows),versusNative=delta(rows,h,"native"),versusTwo=delta(rows,h,"2"),
                 versusFitted=delta(rows,h,"fitted"),differentTraces=sum(sum(r["diverged"+h]) for r in rows))
    primary=str(plan["primary"]);all_cases=stats[primary,"all"];live=stats[primary,"bothLive"]
    passes=all(all_cases[k]["interval"][0]>0 and live[k]["rate"]>=0 for k in ("versusNative","versusTwo"))
    result=dict(cases=len(choices),summary={h+"-"+k:v for (h,k),v in stats.items()},passes=passes,
                code=sha(Path(__file__)),choices=sha(out/"sealed-choices.json"))
    save(out/"pins.json",pins);save(out/"review.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("evaluate horizon on independent realized continuations"):main()
