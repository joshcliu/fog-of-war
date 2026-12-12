"""Transfer future native evaluations from ordinary play into a paired move ranker."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.submission_composition.study import read,save,sha
from research.future_search_value import features,FutureSearchValue

PLAN=Path(__file__).with_name("future_search_distillation.json")


def future_q(packet):
    r=packet["row"];g=r.get("kingGuard") or {};q=(g.get("values") or {}).get(r.get("move"))
    if (not r.get("error") and g.get("completed") and g.get("endpoint")==packet["ply"]
            and g.get("digest")==r.get("digest") and isinstance(q,(int,float)) and -1.000001<=q<=1.000001):
        return (1+q)/2
    return None


def natural(job):
    folder,seat,opening,initial=job; white=seat=="white"
    views=[]; points={};inputs={}
    r=read(folder/"result.json")
    end=initial+r["plies"]
    y=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==white)
    for kind,p in packets(folder/seat):
        if kind=="input":
            if p.get("op")=="restore":views=list(p["observations"])
            elif p.get("op")=="observe":views.append(p["observation"])
        elif "row" in p:
            t=p["ply"];assert len(views)==t+1 and p["observation"]==views[-1]
            points[t]=future_q(p)
            if (t-initial)%4==2:
                inputs[t]=features(views,white,p["move"])
    X=[];Y=[];counts=Counter()
    for t,x in inputs.items():
        target=y if t+8>=end else points[t+8]
        if target is None:
            counts["excludedMissingFutureScore"]+=1
            continue
        counts["terminal" if t+8>=end else "futureSearch"]+=1
        X.append(x);Y.append(target)
    return opening,X,Y,counts


def train_future(args,seed):
    counts=Counter();X=[];Y=[];opened=[]
    with ProcessPoolExecutor(4) as pool:
        for op,x,y,c in pool.map(natural,args,chunksize=4):
            X.extend(x);Y.extend(y);opened.extend([op]*len(y));counts.update(c)
    x=np.array(X);y=np.array(Y);ns=Counter(opened)
    w=np.array([1/(len(ns)*ns[g]) for g in opened])
    mean=w@x;scale=np.sqrt(w@((x-mean)**2)).clip(.1)
    rng=np.random.default_rng(seed)
    a=rng.normal(size=(x.shape[1],96))/np.sqrt(x.shape[1]);b=rng.uniform(-1.,1.,96)
    h=np.tanh(np.clip((x-mean)/scale,-5,5)@a+b)
    hm=w@h;ym=w@y
    h-=hm
    v=np.linalg.solve(h.T@(h*w[:,None])+.01*np.eye(96),h.T@(w*(y-ym)))
    model=FutureSearchValue(dict(mean=mean,scale=scale,projection=a,bias=b,weight=v,intercept=ym-hm@v))
    return model,dict(counts=counts,turns=len(y),openings=len(ns))


def origin_inputs(c,p):
    src=p["cases"][str(next(i for i,v in p["cases"].items() if v["id"]==c["id"]))]
    private=read(ROOT/p["discovery"]/c["id"]/(src["side"]+"-private.json"))
    return {a:features(private["observations"],src["side"]=="white",a) for a in c["actions"]}


def fit_pair(cases,plans,model):
    x=[];y=[];keys=[]
    for c in cases:
        choices=origin_inputs(c,plans[c["cohort"]])
        score={a:np.mean([r["points"] for r in c["rows"] if r["move"]==a]) for a in choices}
        pairs=list(combinations(sorted(choices),2))
        for a,b in pairs:
            u,v=choices[a],choices[b]
            x.append(np.r_[u-v,model.predict(u)-model.predict(v)])
            y.append(score[a]-score[b]);keys.append((c["opening"],c["cohort"],c["id"]))
    counts=Counter(keys);parents=Counter(k[0] for k in counts)
    w=np.array([1/(len(parents)*parents[k[0]]*counts[k]) for k in keys])
    x=np.array(x);y=np.array(y);scale=np.sqrt(w@(x*x)).clip(.1)
    z=x/scale;params=[]
    for f in (z[:,:-1],z):
        v=np.linalg.solve(f.T@(f*w[:,None])+.10*np.eye(f.shape[1]),f.T@(w*y))
        params.append((v/scale[:len(v)]).tolist())
    return params


def choose(c,src,future,direct,aug):
    feat=origin_inputs(c,src)
    scores={a:float(future.predict(v)) for a,v in feat.items()}
    values={"direct":{a:float(np.dot(v,direct)) for a,v in feat.items()},
            "augmented":{a:float(np.dot(np.r_[v,scores[a]],aug)) for a,v in feat.items()},
            "futureAlone":scores}
    native=c["native"];out={"native":native}
    for label,targets in values.items():
        m=min(targets,key=lambda a:(-targets[a],a!=native,a))
        out[label]=m if targets[m]-targets[native]>=.04 else native
    return dict(id=c["id"],cohort=c["cohort"],opening=c["opening"],moves=out,values=values)


def grade(test,locked,seed):
    by={(r["cohort"],r["id"]):r for r in test}
    groups=defaultdict(list);switches=set();gains=Counter();example=[]
    for s in locked:
        c=by[s["cohort"],s["id"]];table=defaultdict(list)
        for r in c["rows"]:
            table[r["op"],r["move"]].append(r["points"])
        scores=np.array([[np.mean(table[o,s["moves"][k]]) for k in ("native","direct","augmented","futureAlone")]
                         for o in ("release","misty-resolve")])
        groups[c["opening"]].append(scores)
        if s["moves"]["augmented"]!=s["moves"]["native"]:
            switches.add(c["opening"]);example.append(dict(id=c["id"],cohort=c["cohort"],scores=scores.tolist(),moves=s["moves"]))
    matrix=np.stack([np.mean(items,axis=0) for items in groups.values()])
    averages=matrix.mean(axis=0)
    d=matrix.mean(axis=1);delta=np.stack([d[:,2]-d[:,0],d[:,2]-d[:,1]],axis=1)
    rng=np.random.default_rng(seed)
    interval=np.quantile(delta[rng.integers(len(delta),size=(10000,len(delta)))].mean(axis=1),[.025,.975],axis=0).T
    return dict(origins=len(locked),openings=len(groups),switches=len(example),switchOpenings=len(switches),
                scores=averages.tolist(),gain=delta.mean(axis=0).tolist(),interval=interval.tolist(),changes=example,
                passed=bool(len(switches)>=6 and np.min(interval[:,0])>0 and np.min(averages[:,2]-averages[:,0])>=0))


def main():
    p=read(PLAN);out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    try:
        d=ROOT/p["source"];assert sha(d/"short-returns.json")==read(d/"review.json")["labels"]
        sets=read(d/"short-returns.json");train=sets["fit"]
        test=[r for r in sets["test"] if r["native"] in r["actions"]]
        assert {r["opening"] for r in train}.isdisjoint(r["opening"] for r in sets["test"])
        subsets=defaultdict(set)
        for c in train:subsets[c["cohort"]].add(c["id"])
        plans={n:read(ROOT/"results"/n/"protocol.json") for n in {c["cohort"] for c in train+test}}
        keys={(c["cohort"],c["id"]):c["opening"] for c in train}
        jobs=[]
        for n,ids in subsets.items():
            plan=plans[n]
            for j in plan["jobs"]:
                c=plan["cases"][str(j["parent"])]
                if c["id"] in ids:jobs.append((ROOT/plan["output"]/f"branch-{j['index']:04d}",c["side"],keys[n,c["id"]],c["ply"]))
        future,fit=train_future(jobs,p["seed"])
        direct,aug=fit_pair(train,plans,future)
        save(out/"weights.json",dict(future=future.artifact(),direct=direct,augmented=aug))
        frozen=read(out/"weights.json")
        # The selection functions take a private prefix, model parameters and candidate moves only.
        locked=[choose({k:c[k] for k in ("id","cohort","opening","native","actions")},plans[c["cohort"]],
                       FutureSearchValue(frozen["future"]),frozen["direct"],frozen["augmented"]) for c in test]
        save(out/"sealed.json",locked)
        result=grade(test,read(out/"sealed.json"),p["seed"]+1)
        result.update(fit=fit,weights=sha(out/"weights.json"),seal=sha(out/"sealed.json"),protocol=sha(PLAN),
                      code={str(q.relative_to(ROOT)):sha(q) for q in (Path(__file__).resolve(),ROOT/"research/future_search_value.py",ROOT/"research/private_opponent_style.py")})
        save(out/"review.json",result);print({k:v for k,v in result.items() if k not in ("changes","code")})
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)));raise


if __name__=="__main__":
    with compute_slot("distill future private searches and fit terminal action residuals"):
        main()
