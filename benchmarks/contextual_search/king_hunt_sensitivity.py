"""Independent paired recount and sensitivity to openings shared with the frozen model's fit."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.contextual_search.king_hunt_study import OUT,P,read,score,save


def paired(cells):
    values=defaultdict(list)
    for (opponent,seed),rows in cells.items():
        if len(rows)==2:
            values[opponent].append(np.mean(rows,axis=0))
    rng=np.random.default_rng(7171601)
    draws=[]
    points=[]
    for opponent,items in sorted(values.items()):
        a=np.asarray(items)
        points.append(a.mean(axis=0))
        draws.append(a[rng.integers(len(a),size=(20000,len(a)))].mean(axis=1))
    point=np.mean(points,axis=0)
    res=np.mean(draws,axis=0)
    return dict(pairs={k:len(v) for k,v in values.items()},brier=point.tolist(),
                adaptiveMinusGeneric=float(point[4]-point[2]),
                adaptiveMinusGeneric95=np.quantile(res[:,4]-res[:,2],[.025,.975]).tolist())


def main():
    entries=read(ROOT/"results/local-population-rollout-policies-2026-11-16-v1/families.json")
    seen={e["opening"] for g in entries.values() for e in g}
    pins=read(OUT/"sealed.json")["games"]
    all_games=defaultdict(list)
    fresh=defaultdict(list)
    for folder in sorted((ROOT/P["panel"]).glob("release-population-*/game")):
        spec,records,_,_=score(folder,pins[folder.parent.name])
        if not records:
            continue
        frames=read(folder/"replay.json")["frames"]
        opening=sha256(" ".join(r["move"] for r in frames[1:9]).encode()).hexdigest()
        cell=spec["opponent"],spec["seed"]
        risk=np.mean([r["brier"] for r in records],axis=0)
        all_games[cell].append(risk)
        if opening not in seen:
            fresh[cell].append(risk)
    result=dict(completePairsEqualOpponent=paired(all_games),bothOpeningsNovel=paired(fresh))
    save(OUT/"paired-sensitivity.json",result)
    print(result)

if __name__=="__main__":
    main()
