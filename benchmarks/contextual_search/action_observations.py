"""Count action-specific private outcomes and check exact weighted tactical readouts."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import math
import statistics
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter"),str(ROOT/"agent")]
from referee import FowBoard
from reference.native import NativeBelief
from benchmarks.contextual_search.action_labels import SOURCE,exposure_menu
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

def worker(spec):
    path=SOURCE/(spec["id"]+".json")
    assert sha(path)==read(SOURCE/"sealed.json")["hashes"][spec["id"]]
    side=spec["color"]=="white";engine=NativeBelief(side,1,SOURCE/"context.so");rows=[]
    try:
        for r in read(path)["rows"]:
            support=r["policies"][2]
            if len(support)<32:continue
            by=defaultdict(Counter);flat=Counter()
            for fen,weight in support.items():
                b=FowBoard(fen);exp=exposure_menu(b);views=engine.expand_views(b)
                assert exp.keys()==views.keys()
                for m,d in exp.items():
                    by[m][(views[m][side],d)]+=weight
                    flat[m]+=weight*d
            record={}
            for m,h in by.items():
                assert abs(sum(h.values())-1)<1e-8
                obs=Counter()
                for (view,d),p in h.items():obs[view]+=p
                # Danger remains a statistic inside the actionable observation bin.
                recovered=sum(p for (view,d),p in h.items() if d)
                assert abs(recovered-flat[m])<1e-10
                record[m]=dict(views=len(obs),effective=1/sum(w*w for w in obs.values()),
                               largest=max(obs.values()),joint=len(h),danger=flat[m])
            rows.append(dict(ply=r["ply"],worlds=len(support),played=r["own"],moves=record))
    finally:engine.close()
    return dict(id=spec["id"],rows=rows)

if __name__=="__main__":
    with compute_slot("measure private observation groups for each possible move"):
        out=ROOT/"results/local-context-action-observations-2026-11-16-v1";out.mkdir(exist_ok=False)
        save(out/"design.json",dict(purpose="Exploratory follow-up to global one-ply equivalence counts. For all 173 positions with at least 32 reconstructed worlds, measure the median number of successor private observations per action, across actions then positions. Compare with the already played action, effective outcome count and largest probability mass. Check exact agreement of class-weighted and ungrouped immediate threat probabilities. No future opponent move, search speedup or score inferred.",source=sha(SOURCE/"sealed.json"),code=sha(Path(__file__))))
        with ProcessPoolExecutor(max_workers=6) as pool:games=list(pool.map(worker,[g["spec"] for g in read(SOURCE/"positions.json")]))
        save(out/"positions.json",games)
        rows=[r for g in games for r in g["rows"]]; assert len(rows)==173
        counts={stat:statistics.median(statistics.median(a[stat] for a in r["moves"].values()) for r in rows)
                for stat in ("views","effective","largest","joint")}
        played={s:statistics.median(r["moves"][r["played"]][s] for r in rows) for s in counts}
        report=dict(positions=len(rows),actions=sum(len(r["moves"]) for r in rows),medianWorlds=statistics.median(r["worlds"] for r in rows),
                    typicalAction=counts,playedAction=played)
        save(out/"review.json",report);print(report,flush=True)

