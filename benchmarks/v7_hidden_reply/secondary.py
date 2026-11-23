"""Aggregate only genuinely repeated, already frozen policy contrasts."""
import json
from pathlib import Path
from statistics import mean
import numpy as np
from benchmarks.v7_hidden_reply.verify import ROOT, TARGET, PARENT, sha, read

HERE=Path(__file__).resolve().parent
PLAN=read(HERE/"secondary.json")
def games(study):
    p=ROOT/"results"/study
    data=read(p/"protocol.json")
    assert data["release"]=="c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258"
    assert data["clock"]==[180,2] and data["opponents"]==["v7","v6","misty","greedy"]
    target_path=f"results/{TARGET}/brain"
    parent_path=f"results/{PARENT}/brain"
    target_sha=read(ROOT/"results"/TARGET/"build.json")["brain"]
    if study==TARGET:
        assert sha(p/"brain")==target_sha
        names={"ordinary":"ordinary","challenger":"mobility"}
    else:
        assert data["remoteHashes"][target_path]==target_sha
        if study==PARENT:
            assert read(p/"build.json")["brain"]==sha(p/"brain")
            names={"ordinary":"ordinary","mobility":"mobility","combined":"generic"}
        else:
            assert data["remoteHashes"][parent_path]==read(ROOT/"results"/PARENT/"build.json")["brain"]
            names={"ordinary":"ordinary","mobility":"mobility","threat":"generic"}
    rs={}
    assert read(p/"result.json")["stage"]=="match"
    for f in (p/"match").glob("*/audited.json"):
        g=read(f);v=names.get(g.get("variant",g["arm"]))
        if v:
            key=(tuple(g["opening"]),g["seed"],g["opponent"],g["color"],v)
            assert key not in rs
            rs[key]=g["points"]
    return rs

def run():
    output={}
    aliases={"targeted mobility":"mobility","ordinary v7":"ordinary","generic combined":"generic"}
    for name,studies in PLAN["contrasts"].items():
        a,b=map(aliases.__getitem__,name.split(" minus "))
        grouped={s:games(s) for s in studies}
        overlaps=set()
        for s,rs in grouped.items():
            openings={k[0] for k in rs}
            assert not overlaps.intersection(openings)
            overlaps.update(openings)
        result={}
        for group,rivals in {"field":("v7","v6","misty","greedy"),"obscuro":("v7","v6"),
                             "other":("misty","greedy"),**{k:(k,) for k in ("v7","v6","misty","greedy")}}.items():
            panels=[]
            for s,rs in grouped.items():
                blocks=sorted({(k[0],k[1]) for k in rs})
                panels.append(np.array([mean(rs[op,seed,rival,c,a]-rs[op,seed,rival,c,b]
                                      for rival in rivals for c in ("white","black")) for op,seed in blocks]))
            rng=np.random.default_rng(PLAN["bootstrapSeed"])
            draws=np.mean([rng.choice(x,size=(10000,len(x)),replace=True).mean(axis=1) for x in panels],axis=0)
            result[group]=dict(delta=float(np.mean([np.mean(x) for x in panels])),paired95=np.quantile(draws,[.025,.975]).tolist(),
                blocks=sum(map(len,panels)),perCohort={s:float(np.mean(x)) for s,x in zip(studies,panels)})
        output[name]=result
    return output
if __name__=="__main__":print(json.dumps(run(),indent=2))
