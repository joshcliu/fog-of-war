"""Learn one-reply defense failure inside simulated boards, with authentic private cues."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import referee
from benchmarks.leaf_learning.conversion_data import opening
from benchmarks.leaf_learning.conversion_fit import fit_head, interval, logistic, transform
from benchmarks.paper_clock.study import save,sha

FEATURES=("losingShare","logMenu","attackers","material","ply","visibleAttacker",
          "visibleDeparture","lostOwnPiece","changedContents","changedVisibility","unchanged")
MATERIAL=dict(zip("pnbrqk",(1,3,3,5,9,0)))


def read_game(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as stream:return json.load(stream)


def roster(plan):
    manifest=json.loads((ROOT/plan["publicManifest"]).read_text())
    assert manifest["bothTop20"]
    available={r["id"]:r for r in manifest["games"]}
    roster=json.loads((ROOT/plan["publicRoster"]).read_text())
    transfer=[]
    for f in sorted((ROOT/plan["transfer"]).glob("*/replay.json.gz")):
        g=read_game(f);spec=json.loads((f.parent/"spec.json").read_text())
        transfer.append(dict(id=g["id"],split="linux",opening=opening(g),seed=spec["seed"],path=str(f.relative_to(ROOT)),sha256=sha(f)))
    assert len(transfer)==144
    reserved={r["opening"] for r in transfer}
    public=[r for r in roster if r["split"]!="linux"]
    assert len(public)==1800
    for r in public:
        assert r["path"]==available[r["id"]]["path"] and sha(ROOT/r["path"])==r["sha256"]==available[r["id"]]["sha256"]
    chosen=[r for r in public if r["split"]!="overlap" and r["opening"] not in reserved]+transfer
    openings=defaultdict(set)
    for r in chosen:openings[r["opening"]].add(r["split"])
    assert all(len(v)==1 for v in openings.values())
    return chosen,len(public)+len(transfer)-len(chosen)


def extract(case):
    g=read_game(ROOT/case["path"]);assert opening(g)==case["opening"]
    frames=g["frames"];b=referee.FowBoard();rows=[];censored=Counter()
    for i,frame in enumerate(frames[:-1]):
        me=b.turn; side="white" if me else "black"; king=b.king(me)
        attackers=b.attackers(not me,king)
        move=b.parse_uci(frames[i+1]["move"])
        if attackers:
            legal=referee.fow_moves(b)
            lost=[]
            for a in legal:
                b.push(a)
                lost.append(b.is_attacked_by(b.turn,b.king(me)))
                b.pop()
            y=lost[legal.index(move)]
            assert y==(i+2==len(frames) and g["reason"]=="King capturable")
            if all(lost) or not any(lost) or not i:
                censored["noChoiceOrPrior"]+=1
            else:
                view=frame[side];assert view==referee.observation(b,me)
                prev=frames[i-1][side]
                seen={view[s] for s in attackers if view[s]!="?"}
                # Departure is a cue in the defender's views, independent of true UCI.
                departure=any(was in seen and now not in (was,"?") for was,now in zip(prev,view))
                own=lambda ch: ch not in ("?","-") and ch.isupper()==me
                lost_piece=sum(map(own,prev))>sum(map(own,view))
                changed=sum(a!=bb and "?" not in (a,bb) for a,bb in zip(prev,view))
                mask=sum((a=="?")!=(bb=="?") for a,bb in zip(prev,view))
                white=sum(MATERIAL.get(ch.lower(),0)*(1 if ch.isupper() else -1) for ch in frame["board"])
                x=[sum(lost)/len(legal),float(np.log(len(legal))),len(attackers),white if me else -white,
                   min(i,160)/160,bool(seen),departure,lost_piece,changed,mask,view==prev]
                rows.append(dict(ply=i,x=x,y=int(y),side=side,move=move.uci()))
        b.push(move)
    return dict(**case,examples=rows,censored=dict(censored))


def fit(sets):
    train=[g for g in sets if g["split"]=="train" and g["examples"]]
    x=np.array([r["x"] for g in train for r in g["examples"]],dtype=float)
    y=np.array([r["y"] for g in train for r in g["examples"]])
    w=np.array([1/len(g["examples"]) for g in train for _ in g["examples"]])
    center=np.average(x,axis=0,weights=w);scale=np.sqrt(np.average((x-center)**2,axis=0,weights=w));scale=np.maximum(scale,1e-7)
    frozen={}
    for k in (5,6,11):
        formatted=transform(x[:,:k],center[:k],scale[:k])
        frozen[k]=fit_head(formatted,y,w).ravel()
    prevalence=float(np.average(y,weights=w))
    def predict(examples):
        x=np.array([r["x"] for r in examples],dtype=float)
        return {"prevalence":np.full(len(x),prevalence),**{name:logistic(transform(x[:,:k],center[:k],scale[:k])@frozen[k]) for name,k in (("geometry",5),("visible",6),("history",11))}}
    return predict,dict(features=FEATURES,centers=center.tolist(),scales=scale.tolist(),
                        weights={str(k):v.tolist() for k,v in frozen.items()},prevalence=prevalence)


def main(planpath):
    p=json.loads(planpath.read_text());out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    cases,excluded=roster(p);save(out/"roster.json",cases)
    with ProcessPoolExecutor(max_workers=4) as pool:
        data=list(pool.map(extract,cases,chunksize=8))
    with (out/"examples.jsonl").open("x") as f:
        for g in data:print(json.dumps(g,separators=(",",":")),file=f)
    predict,model=fit(data)
    save(out/"model.json",model)
    panels={}
    for name in ("train","validation","test","linux"):
        games=[g for g in data if g["split"]==name and g["examples"]];losses=defaultdict(list);event=defaultdict(list)
        for g in games:
            sample=g["examples"];target=np.array([r["y"] for r in sample])
            for r in sample:event["visible" if r["x"][5] else "hidden"].append(r["y"])
            for label,v in predict(sample).items():losses[label].append(float(np.mean((v-target)**2)))
        paired=interval(games,np.array(losses["visible"])-losses["history"],471901)
        panels[name]=dict(games=len(games),events=sum(map(len,event.values())),outcomes={k:[sum(v),len(v)] for k,v in event.items()},
            brier={k:float(np.mean(v)) for k,v in losses.items()},improvement=paired)
    lin=panels["linux"]["improvement"]
    passes=all(panels[k]["improvement"]["mean"]>0 for k in ("validation","test")) and lin["mean"]>=.005 and lin["interval"][0]>0 and lin["families"]>=8 and all(v["games"]>=(100 if k=="train" else 30) for k,v in panels.items())
    save(out/"summary.json",dict(advance=bool(passes),panels=panels,excluded=excluded,hashes={str(q.relative_to(ROOT)):sha(q) for q in (planpath,Path(__file__),out/"examples.jsonl",out/"model.json",ROOT/p["publicRoster"],ROOT/p["publicManifest"])}))
    print(json.dumps(panels),flush=True)


if __name__=="__main__":main(Path(sys.argv[1]).resolve())
