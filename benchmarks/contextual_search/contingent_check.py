"""Check the observation-conditioned search interface on archived private distributions."""
from collections import Counter
from pathlib import Path
import math
import random
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.action_labels import SOURCE
from benchmarks.contextual_search.contingent import transition
from benchmarks.contextual_search.reply_views import kernel,OUT as FORECAST
from benchmarks.submission_composition.study import read,save,sha

if __name__=="__main__":
    with compute_slot("check next-decision beliefs and representative branch backups"):
        out=ROOT/"results/local-observation-continuation-prototype-2026-11-16-v1";out.mkdir(exist_ok=False)
        source=read(FORECAST/"sealed.json")
        assert source["forecasts"]==sha(FORECAST/"forecasts.json")
        save(out/"design.json",dict(input=source,protocol="First wide private position with at least eight possible live observation groups, in the first eligible game for each opponent and color in the existing archive. Verify all group masses against the independently sealed aggregate forecasts, then inspect every represented next board using the official referee. Preserve normalized successor beliefs, terminal probabilities and all residual mass. Fixed budgets 1, 8, 32 and exhaustive. The mock evaluation checks arithmetic. No policy fitting or strength comparison."))
        forecasts=read(FORECAST/"forecasts.json");chosen=set();records=[]
        model,raw,buf,_,_=kernel()
        for g in forecasts:
            path=SOURCE/(g["id"]+".json");f=read(path);spec=f["spec"]
            family=(spec["color"],spec["opponent"])
            if family in chosen:continue
            rec=next((q for q in g["positions"] if q["classes"]>=8),None)
            if rec is None:continue
            row=next(r for r in f["rows"] if r["ply"]==rec["ply"]);chosen.add(family)
            assert sha(path)==read(SOURCE/"sealed.json")["hashes"][g["id"]]
            start=time.monotonic()
            tree=transition(row["policies"][2],row["own"],model,raw,buf)
            seconds=time.monotonic()-start
            expected=rec["observations"];mass=1.-tree.excluded_prior
            assert set("|".join(h) for h in tree.children)==expected.keys()
            remaining=0;future=set();weighted={}
            for h,worlds in tree.children.items():
                p=math.fsum(worlds.values());assert abs(mass*p-expected["|".join(h)])<1e-9
                remaining+=len(worlds)
                for fen in worlds:
                    b=FowBoard(fen);assert b.turn==(family[0]=="white") and observation(b,b.turn)==h[1]
                    future.add(fen)
                # Observable test function with a deliberately different value across histories.
                weighted[h]=h[1].count("?")/64.
            baseline=sum(math.fsum(v.values())*weighted[k] for k,v in tree.children.items())
            sides={}
            for budget in (1,8,32,len(tree.children)):
                rng=random.Random(5);samples=list(tree.allocate(budget,rng))
                assert len(samples)==min(budget,len(tree.children)) and len({x[0] for x in samples})==len(samples)
                assert abs(sum(x[1] for x in samples)+sum(tree.terminal.values())-1)<1e-10
                for _,_,worlds in samples:assert abs(math.fsum(worlds.values())-1)<1e-10
                if budget>=len(tree.children):
                    assert abs(sum(w*weighted[k] for k,w,_ in samples)-baseline)<1e-12
                else:
                    head=samples[:-1]; tail=[k for k in tree.children if k not in {a for a,_,_ in head}]
                    tw=samples[-1][1];probs=[math.fsum(tree.children[k].values())/tw for k in tail]
                    avg=sum(w*weighted[k] for k,w,_ in head)+tw*sum(p*weighted[k] for k,p in zip(tail,probs))
                    assert abs(avg-baseline)<1e-12
                sides[str(budget)]=len(samples)
            records.append(dict(game=g["id"],ply=row["ply"],action=row["own"],inputWorlds=len(row["policies"][2]),
                liveHistories=len(tree.children),distinctFens=len(future),posteriorEntries=remaining,terminal=tree.terminal,
                budgets=sides,pythonConstructionSeconds=seconds))
        assert len(records)==4
        save(out/"review.json",dict(cases=records,passed=True))
        print(records)

