"""Use cheap rollout prefixes as a control variate for a terminal move comparison."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations, permutations
from pathlib import Path
import json
import math
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.private_opponent_style import WORTH

PLAN = Path(__file__).with_name("paired_multifidelity.json")
DEFENDERS = ("release", "misty-resolve")


def inventory(view, white):
    return sum(WORTH[ch.lower()] for ch in view if ch.isalpha() and ch.isupper() == white)


def prefix_features(d, c, base, steps, y):
    if len(steps) <= 8:
        return [2*y-1]*2, "terminal", len(steps)
    white = base.turn
    start = observation(base, white)
    b = base.copy(stack=False)
    taken = 0
    for e in steps[:8]:
        m = b.parse_uci(e["move"])
        if b.turn == white:
            v = observation(b, white)
            assert v[m.from_square].isalpha() and v[m.to_square] != "?"
            dest = v[m.to_square].lower()
            if dest in WORTH:
                taken += WORTH[dest]
            elif v[m.from_square].lower() == "p" and m.from_square%8 != m.to_square%8:
                taken += 1
        b.push(m)
    view = observation(b, white)
    advantage = math.tanh((inventory(view, white) - inventory(start, white) + taken)/5.)
    for kind, packet in packets(d/c["side"]):
        if kind != "output" or "row" not in packet or packet.get("ply") != c["ply"]+8:
            continue
        assert packet["observation"] == view and packet["move"] == steps[8]["move"]
        r = packet["row"]
        g = r.get("kingGuard") or {}
        q = (g.get("values") or {}).get(r["move"])
        if (g.get("completed") and g.get("endpoint") == c["ply"]+8 and g.get("digest") == r.get("digest")
                and not r.get("error") and isinstance(q,(float,int)) and -1.000001<=q<=1.000001):
            return [q,advantage], "current search", 9
        return [0.,advantage], "no current search score", 9
    raise AssertionError((str(d), "missing eight-ply decision"))


def collect(args):
    root, c, origin, jobs, hashes, opening = args
    b = FowBoard()
    for f in read(origin/"prefix.json"):
        b.push_uci(f["move"])
    rows=[]
    for j in jobs:
        d=root/f"branch-{j['index']:04d}"
        assert [sha(d/"result.json"),sha(d/"moves.jsonl")] == hashes[str(j["index"])]
        result=read(d/"result.json")
        assert result["job"]==j and result["status"]=="complete"
        steps=[json.loads(line) for line in (d/"moves.jsonl").read_text().splitlines()]
        y=.5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==b.turn)
        x,source,n=prefix_features(d,c,b,steps,y)
        rows.append(dict(op=j["opponent"],repeat=j["repeat"],move=steps[0]["move"],points=y,x=x,source=source,
                         cost=sum(x["elapsed"] for x in steps),short=sum(x["elapsed"] for x in steps[:n])))
    original=c.get("native") or c.get("policy",{}).get("native")
    return dict(cohort=root.name,id=c["id"],opening=opening,actions=c["actions"],native=original,rows=rows)


def tables(c):
    data={(r["op"],r["repeat"],r["move"]):r for r in c["rows"]}
    repeats=sorted(set(r["repeat"] for r in c["rows"]))
    for a,b in combinations(sorted(c["actions"]),2):
        y=[];x=[];cost=[]
        for i in repeats:
            parts=[(data[o,i,a],data[o,i,b]) for o in DEFENDERS]
            y.append([u["points"]-v["points"] for u,v in parts])
            x.append(np.mean([np.subtract(u["x"],v["x"]) for u,v in parts],axis=0))
            cost.append([sum(u[k]+v[k] for u,v in parts) for k in ("cost","short")])
        yield (a,b),np.array(y),np.array(x),np.array(cost)


def fit(cases):
    families=defaultdict(list)
    for c in cases:
        pairs=[]
        for _,y,x,_ in tables(c):
            assert len(x)==2
            dx=x[0]-x[1]
            pairs.append(np.r_[np.outer(dx,dx).ravel(),dx*(y[0].mean()-y[1].mean())])
        if pairs:
            families[c["opening"]].append(np.mean(pairs,axis=0))
    moments=np.mean([np.mean(a,axis=0) for a in families.values()],axis=0)
    return np.linalg.solve(moments[:4].reshape(2,2)+.02*np.eye(2),moments[4:])


def test(c,beta):
    results=[]; native=[]
    for (a,b),y,x,cost in tables(c):
        result=[]; versus=[]
        for i,j,k,t in permutations(range(4)):
            base=y[i].mean()
            corrected=base+beta @ ((x[i]+x[j]+x[k])/3-x[i])
            double=(base+y[j].mean())/2
            short=(x[i,0]+x[j,0]+x[k,0])/6
            estimates=np.array([corrected,double,base,short])
            truth=y[t]
            risks=(estimates-truth.mean())**2
            gains=np.sign(estimates)*truth.mean()/2
            gap=(np.sign(corrected)-np.sign(double))*truth/2
            costs=[cost[i,0]+cost[j,1]+cost[k,1],cost[i,0]+cost[j,0]]
            result.append(np.r_[risks,gains,gap,costs])
            if c["native"] in (a,b):
                baseline=(1 if c["native"]==a else -1)*truth.mean()/2
                versus.append(gains-baseline)
        results.append(np.mean(result,axis=0))
        if versus:native.append(np.mean(versus,axis=0))
    return dict(opening=c["opening"],cohort=c["cohort"],id=c["id"],means=np.mean(results,axis=0).tolist(),
                versusExplicitNative=np.mean(native,axis=0).tolist() if native else None)


def aggregate(cases,key="means"):
    group=defaultdict(list)
    for c in cases:
        if c[key] is not None:
            group[c["opening"]].append(c[key])
    return np.array([np.mean(v,axis=0) for v in group.values()])


def main():
    p=read(PLAN);out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    try:
        archive=ROOT/p["source"]
        assert sha(archive/"origins.json")==read(archive/"review.json")["rowsSha"]
        rows=read(archive/"origins.json")
        plan_cache={}; args=[]
        for r in rows:
            if not r["pairs"]: continue
            name=r["cohort"]
            root=ROOT/"results"/name
            if name not in plan_cache:
                plan_cache[name]=read(root/"protocol.json")
            source=plan_cache[name]
            c=next(c for c in source["cases"].values() if c["id"]==r["id"])
            jobs=[j for j in source["jobs"] if j["parent"]==c["index"]]
            args.append((root,c,ROOT/source["discovery"]/c["id"],jobs,r["hashes"],r["opening"]))
        eligible=lambda a:len(set(j["repeat"] for j in a[3]))
        testing=[a for a in args if eligible(a)==4]
        hold={a[-1] for a in testing}
        training=[a for a in args if eligible(a)==2 and a[-1] not in hold]
        assert len(training)>0 and all(eligible(a) in (2,4) for a in args)
        with ProcessPoolExecutor(4) as pool:
            train=list(pool.map(collect,training,chunksize=2))
            beta=fit(train);save(out/"slope.json",dict(beta=beta.tolist(),openings=sorted({c["opening"] for c in train})))
            held=list(pool.map(collect,testing,chunksize=2))
        save(out/"short-returns.json",dict(fit=train,test=held))
        scored=[test(c,beta) for c in held]
        save(out/"ranks.json",scored)
        groups=aggregate(scored);m=groups.mean(axis=0);by_native=aggregate(scored,"versusExplicitNative")
        delta=np.stack([groups[:,0]-groups[:,1],groups[:,4]-groups[:,5],groups[:,8],groups[:,9]],axis=1)
        rng=np.random.default_rng(p["seed"])
        boot=delta[rng.integers(len(delta),size=(10000,len(delta)))].mean(axis=1)
        interval=np.quantile(boot,[.025,.975],axis=0).T
        all_cost=np.array([c["means"][-2:] for c in scored]).sum(axis=0)
        totals=dict(trainOrigins=len(train),testOrigins=len(held),testOpenings=len(groups),trainGames=sum(len(c["rows"]) for c in train),
                    testGames=sum(len(c["rows"]) for c in held),beta=beta.tolist(),means=m.tolist(),interval=interval.tolist(),
                    sources=dict(Counter(r["source"] for c in held for r in c["rows"])),meanVsNative=by_native.mean(axis=0).tolist(),
                    explicitNativeOpenings=len(by_native),clockRatio=all_cost[0]/all_cost[1],
                    qualified=bool(len(groups)>=12 and all_cost[0]<all_cost[1] and interval[0,1]<0 and interval[1,0]>0 and min(m[8:10])>=0),
                    model=sha(out/"slope.json"),labels=sha(out/"short-returns.json"),code=sha(Path(__file__)),protocol=sha(PLAN))
        save(out/"review.json",totals);print(totals)
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)));raise


if __name__=="__main__":
    with compute_slot("variance reduction for paired terminal training targets"):
        main()
