"""Transfer a frozen observation-based defense forecast to unrelated Linux games."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.rc1_defense_hazard.study import extract,opening,read_game,FEATURES
from benchmarks.leaf_learning.conversion_fit import interval,logistic,transform
from benchmarks.paper_clock.study import save,sha


def select(plan,parent):
    blocked={r["opening"] for r in json.loads((parent/"roster.json").read_text())}
    edges=defaultdict(list)
    total=0
    for source in plan["sources"]:
        for replay in sorted((ROOT/"results"/source/"match").glob("*/replay.json.gz")):
            total+=1;spec=json.loads((replay.parent/"spec.json").read_text())
            key=opening(read_game(replay))
            if key in blocked or len(key.split())!=8:continue
            seed=spec["seed"]
            edge=dict(seed=seed,opening=key,source=source,path=str(replay.relative_to(ROOT)),id=spec["id"],sha256=sha(replay))
            edges[seed].append(edge)
    def order(text):return sha256((plan["id"]+text).encode()).hexdigest()
    for alternatives in edges.values():alternatives.sort(key=lambda e:order(e["path"]))
    selected={}
    def match(seed,visited):
        for edge in edges[seed]:
            op=edge["opening"]
            if op in visited:continue
            visited.add(op)
            if op not in selected or match(selected[op]["seed"],visited):
                selected[op]=edge
                return True
        return False
    for seed in sorted(edges,key=lambda s:order(str(s))):match(seed,set())
    rows=list(selected.values())
    assert len(rows)==len({r["seed"] for r in rows})==len({r["opening"] for r in rows})==len({r["sha256"] for r in rows})
    return sorted(rows,key=lambda r:r["path"]),total


def main(path):
    plan=json.loads(path.read_text());base=ROOT/plan["parent"];out=ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",plan)
    assert sha(base/"model.json")==plan["modelSha256"]
    model=json.loads((base/"model.json").read_text());assert tuple(model["features"])==FEATURES
    selected,total=select(plan,base);save(out/"roster.json",selected)
    with ProcessPoolExecutor(max_workers=4) as pool:data=list(pool.map(extract,selected,chunksize=2))
    scores=[];differences=[];by_source=defaultdict(list)
    for game in data:
        sample=game["examples"]
        if not sample:continue
        x=np.asarray([r["x"] for r in sample],dtype=float);y=np.asarray([r["y"] for r in sample])
        v={}
        for k in (5,6,11):
            pred=logistic(transform(x[:,:k],np.array(model["centers"][:k]),np.array(model["scales"][:k]))@model["weights"][str(k)])
            v[k]=float(np.mean((pred-y)**2))
        differences.append(v[6]-v[11]);by_source[game["source"]].append(v[6]-v[11])
        scores.append(dict(**game,errors=v))
    stats=interval(scores,np.asarray(differences),8199312)
    cohorts={k:dict(games=len(v),difference=float(np.mean(v))) for k,v in by_source.items()}
    qualifies=(len(scores)>=30 and stats["families"]>=8 and stats["mean"]>=.005 and stats["interval"][0]>0 and sum(r["games"]>=5 and r["difference"]>0 for r in cohorts.values())>=2)
    save(out/"forecasts.json",scores)
    report=dict(inventory=total,selected=len(selected),scored=len(scores),events=sum(len(r["examples"]) for r in scores),
        cohorts=cohorts,estimate=stats,advance=bool(qualifies),brier={str(k):float(np.mean([r["errors"][k] for r in scores])) for k in (5,6,11)},
        model=sha(base/"model.json"),roster=sha(out/"roster.json"),predictions=sha(out/"forecasts.json"),code=sha(Path(__file__)))
    save(out/"summary.json",report);print(json.dumps(report))


if __name__=="__main__":main(Path(sys.argv[1]).resolve())
