"""Reproduce sealed moves, terminal scores and the predictor's out-of-sample direction."""
from collections import defaultdict
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.scouting_value.distill_future_search import choose,grade,PLAN
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot
from research.future_search_value import FutureSearchValue


def main():
    p=read(PLAN);out=ROOT/"results"/p["id"]
    result=read(out/"review.json");params=read(out/"weights.json");selection=read(out/"sealed.json")
    source=ROOT/p["source"];sets=read(source/"short-returns.json")
    held={(c["cohort"],c["id"]):c for c in sets["test"]}
    assert result["weights"]==sha(out/"weights.json") and result["seal"]==sha(out/"sealed.json")
    assert set(held)>={(s["cohort"],s["id"]) for s in selection}
    model=FutureSearchValue(params["future"])
    plans={n:read(ROOT/"results"/n/"protocol.json") for n,_ in held}
    groups=defaultdict(list);lookup=[]
    for s in selection:
        c=held[s["cohort"],s["id"]];before={k:c[k] for k in ("cohort","id","opening","native","actions")}
        assert choose(before,plans[c["cohort"]],model,params["direct"],params["augmented"])==s
        by=defaultdict(list)
        for r in c["rows"]:by[r["move"]].append(r)
        native=c["native"];a=s["moves"]["augmented"];score=s["values"]["futureAlone"]
        sign=[];qs=[];ys=[]
        for m in (v for v in c["actions"] if v!=native):
            diff=score[m]-score[native];sign.append(np.sign(diff))
            qs.append(np.mean([r["x"][0] for r in by[m]])-np.mean([r["x"][0] for r in by[native]]))
            ys.append(np.mean([r["points"] for r in by[m]])-np.mean([r["points"] for r in by[native]]))
        groups[c["opening"]].append(np.mean(np.array([(.5+.5*np.sign(q)*np.array(sign)) for q in (qs,ys)]),axis=1))
        if a!=native:
            values={o:np.mean([r["points"] for r in by[a] if r["op"]==o])-np.mean([r["points"] for r in by[native] if r["op"]==o]) for o in ("release","misty-resolve")}
            lookup.append(dict(cohort=c["cohort"],id=c["id"],moves=[native,a],observed=values,
                               estimated=s["values"]["augmented"][a]-s["values"]["augmented"][native]))
    recomputed=grade(list(held.values()),selection,p["seed"]+1)
    assert all(v==result[k] for k,v in recomputed.items())
    matrix=np.array([np.mean(v,axis=0) for v in groups.values()])
    rng=np.random.default_rng(p["seed"]+2)
    draws=matrix[rng.integers(len(matrix),size=(10000,len(matrix)))].mean(axis=1)
    lookup.sort(key=lambda r:sum(r["observed"].values()))
    summary=dict(checked=len(selection),directionAgreement=matrix.mean(axis=0).tolist(),
                 interval=np.quantile(draws,[.025,.975],axis=0).T.tolist(),worst=lookup[0],best=lookup[-1],
                 code=sha(Path(__file__)),model=sha(out/"weights.json"),source=sha(source/"short-returns.json"))
    save(out/"independent-audit.json",summary);print(summary)


if __name__=="__main__":
    with compute_slot("verify private deployment scorer and terminal intervention comparisons"):
        main()
