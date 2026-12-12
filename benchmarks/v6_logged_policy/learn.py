"""One-decision, observation-only advantage learning from V6's logged randomization."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_phase_clock.matrix import interval

PANELS=("phase-clock-50","belief-parallel-playing","white-opening-replication","entry-chance","common-action")
TEST="opportunity-spread"
DATE="2026-11-21-v1"
OUT=ROOT/f"results/local-v6-logged-policy-{DATE}"
PIECES="pnbrqk"
MATERIAL=dict(zip(PIECES,[1,3,3,5,9,0]))
FEATURES=["nativeProbability",*["moves_"+p for p in PIECES],"capturedValue","centerGain",
          "advance","towardOwnKing","distanceToOwnKing","previousEnemyTarget","promotion"]


def read(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:
        return json.load(f)


def save(path,data):
    with path.open("x") as f:
        print(json.dumps(data,indent=2,allow_nan=False),file=f)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def features(side,current,previous,move,p):
    def xy(s):
        return ord(s[0])-97,int(s[1])-1
    def distance(a,b):
        return max(abs(a[0]-b[0]),abs(a[1]-b[1]))
    white=side=="white"
    x,y=src=xy(move[:2])
    u,v=dst=xy(move[2:4])
    piece=current[8*y+x]
    target=current[8*v+u]
    before=previous[8*v+u]
    king=current.index("K" if white else "k")
    square=(king%8,king//8)
    assert piece.lower() in PIECES and piece.isupper()==white
    return [p,*[float(piece.lower()==c) for c in PIECES],MATERIAL.get(target.lower(),0)/9,
            (distance(src,(3.5,3.5))-distance(dst,(3.5,3.5)))/3,
            (v-y)*(1 if white else -1)/7,(distance(src,square)-distance(dst,square))/7,
            distance(dst,square)/7,float(before.lower() in PIECES and before.isupper()!=white),float(len(move)==5)]


def panels(name):
    base=ROOT/f"results/sketch5-v6-{name}-{DATE}"/"match"
    arm="one" if name=="belief-parallel-playing" else "control"
    folders=sorted(base.glob(arm+"-*/spec.json"))
    assert len(folders)==50,(base,len(folders))
    for specfile in folders:
        spec=read(specfile)
        side=spec["color"]
        folder=specfile.parent
        replay=folder/"replay.json.gz"
        trace=folder/(side+".jsonl.gz")
        frames=read(replay)["frames"]
        with gzip.open(trace,"rt") as f:
            rows=[json.loads(line) for line in f]
        offset=int(side=="black")
        decisions=frames[offset+1::2]
        assert len(decisions)-1<=len(rows)<=len(decisions)+1
        record=dict(panel=name,id=spec["id"],seed=spec["seed"],side=side,
                    replay=sha(replay),trace=sha(trace),missing=len(rows)<len(decisions))
        for i,(row,committed) in enumerate(zip(rows,decisions),1):
            assert i==row["decision"] and row["move"]==committed["move"]
            if i<4 or row["decisionSource"]!="search" or row.get("pmax")!=0:
                continue
            distribution=row["strategy"]
            if sum(p>=.1 for p in distribution.values())<2:
                continue
            moves=sorted(distribution)
            probs=np.array([distribution[m] for m in moves])
            assert abs(probs.sum()-1)<1e-9 and all(probs>0)
            j=2*(i-1)+offset
            vals=[features(side,frames[j][side],frames[j-1][side],m,p) for m,p in zip(moves,probs)]
            record.update(turn=i,moves=moves,probs=probs.tolist(),features=vals,missing=False)
            break
        yield record,folder


def labels(record,folder):
    game=read(folder/"replay.json.gz")
    side=record["side"]
    result=game["result"]
    assert result in {"1-0","0-1","1/2-1/2"}
    y=.5 if result=="1/2-1/2" else float((side=="white")== (result=="1-0"))
    if "moves" not in record:
        return None,y
    j=2*(record["turn"]-1)+int(side=="black")+1
    return record["moves"].index(game["frames"][j]["move"]),y


def fit(data):
    gram=4*np.eye(len(FEATURES))
    target=np.zeros(len(FEATURES))
    for r,folder in data:
        a,y=labels(r,folder)
        if a is None:
            continue
        x=np.asarray(r["features"])
        observation=x[a] - np.asarray(r["probs"]) @ x
        gram+=np.outer(observation,observation)
        target+=observation*(y-.5)
    return np.linalg.solve(gram,target)


def predict(r,weights):
    if "moves" not in r:
        return dict(learned=None,leader=None)
    p=np.array(r["probs"])
    s=np.asarray(r["features"])@weights
    active=[i for i in range(len(p)) if p[i]>=.1]
    return dict(learned=min(active,key=lambda i:(-s[i],-p[i],r["moves"][i])),
                leader=min(active,key=lambda i:(-p[i],r["moves"][i])))


def evaluate(data,choices):
    values=[]
    for (r,folder),pred in zip(data,choices,strict=True):
        a,y=labels(r,folder)
        out=dict(seed=r["seed"],eligible=a is not None,missing=r["missing"],points=y)
        for arm in ("learned","leader"):
            j=pred[arm]
            w=float(a==j)/r["probs"][j] if j is not None else 0.
            out[arm+"Weight"]=w
            out[arm]=.5*(w-1)*(y-.5) if j is not None else 0.
        out["difference"]=out["learned"]-out["leader"]
        values.append(out)
    report=dict(n=len(values),eligible=sum(r["eligible"] for r in values),missing=sum(r["missing"] for r in values))
    for arm in ("learned","leader","difference"):
        seeds=sorted({r["seed"] for r in values})
        pairs=[[r[arm] for r in values if r["seed"]==s] for s in seeds]
        assert all(len(p)==2 for p in pairs)
        report[arm]=interval([sum(p)/2 for p in pairs])
        if arm!="difference":
            w=np.array([r[arm+"Weight"] for r in values])
            report[arm]["effectiveN"]=float(w.sum()**2/(w@w)) if any(w) else 0.
    report["passes"]=(report["eligible"]>=20 and all(report[a]["effectiveN"]>=10 for a in ("learned","leader"))
                      and report["learned"]["paired95"][0]>.5*report["missing"]/len(values)
                      and report["difference"]["estimate"]>0)
    return report


def train():
    OUT.mkdir(exist_ok=False)
    data=[pair for name in PANELS for pair in panels(name)]
    assert len({(r["seed"],r["side"]) for r,_ in data})==len(data)
    save(OUT/"inputs.json",[{k:r[k] for k in ("panel","id","seed","side","replay","trace")} for r,_ in data])
    diagnostics={}
    for name in PANELS:
        group=[pair for pair in data if pair[0]["panel"]==name]
        w=fit([pair for pair in data if pair[0]["panel"]!=name])
        diagnostics[name]=evaluate(group,[predict(r,w) for r,_ in group])
    weights=fit(data)
    save(OUT/"model.json",dict(features=FEATURES,weights=weights.tolist(),cases=len(data),
                               eligible=sum("moves" in r for r,_ in data),inputs=sha(OUT/"inputs.json"),
                               design=sha(Path(__file__).with_name("design.md")),code=sha(Path(__file__))))
    save(OUT/"development.json",diagnostics)


def prospective():
    model=read(OUT/"model.json")
    assert model["code"]==sha(Path(__file__)) and model["design"]==sha(Path(__file__).with_name("design.md"))
    data=list(panels(TEST))
    old={r["seed"] for r in read(OUT/"inputs.json")}
    assert not old.intersection(r["seed"] for r,_ in data)
    choices=[predict(r,np.array(model["weights"])) for r,_ in data]
    save(OUT/"prospective-choices.json",dict(model=sha(OUT/"model.json"),rows=[
        dict(id=r["id"],replay=r["replay"],trace=r["trace"],turn=r.get("turn"),**{
            arm:r["moves"][index] if index is not None else None for arm,index in c.items()})
        for (r,_),c in zip(data,choices,strict=True)]))
    result=evaluate(data,choices)
    save(OUT/"prospective.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("V6 logged policy "+sys.argv[1]):
        {"train":train,"prospective":prospective}[sys.argv[1]]()
