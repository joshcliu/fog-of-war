"""Measure how many sampled worlds differ in the consequences of our legal moves."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import statistics
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter"),str(ROOT/"agent")]
from referee import FowBoard,observation
from reference.native import NativeBelief
from benchmarks.contextual_search.action_labels import SOURCE,exposure_menu
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

def group(spec):
    path=SOURCE/(spec["id"]+".json");seal=read(SOURCE/"sealed.json")
    assert sha(path)==seal["hashes"][spec["id"]]
    side=spec["color"]=="white";engine=NativeBelief(side,1,SOURCE/"context.so")
    result=[]
    try:
        for rr in read(path)["rows"]:
            baseline,_,weighted=rr["policies"]
            if not baseline:continue
            classes={a:{k:Counter() for k in ("tactical","observation","both")} for a in ("native","expanded")}
            for i,(fen,mass) in enumerate(weighted.items()):
                b=FowBoard(fen);assert b.turn==side
                exposures=exposure_menu(b);views=engine.expand_views(b)
                actions=sorted(views);assert set(actions)==set(exposures)
                if i==0:
                    for m in actions:
                        b.push_uci(m); assert observation(b,side)==views[m][side];b.pop()
                tactical=tuple((m,exposures[m]) for m in actions)
                obs=tuple((m,views[m][side]) for m in actions)
                for arm,weight in (("native",baseline.get(fen,0)),("expanded",mass)):
                    if weight:
                        for k,key in (("tactical",tactical),("observation",obs),("both",(tactical,obs))):
                            classes[arm][k][key]+=weight
            row={"ply":rr["ply"]}
            for arm,n in (("native",len(baseline)),("expanded",len(weighted))):
                cell={"worlds":n}
                for k,h in classes[arm].items():
                    assert abs(sum(h.values())-1)<1e-7 and 1<=len(h)<=n
                    cell[k]=len(h)
                row[arm]=cell
            result.append(row)
    finally:engine.close()
    return dict(game=spec["id"],rows=result)

if __name__=="__main__":
    with compute_slot("explore exact one-ply equivalences in the wider belief"):
        out=ROOT/"results/local-context-consequence-groups-2026-11-16-v1";out.mkdir(exist_ok=False)
        save(out/"design.json",dict(source=sha(SOURCE/"sealed.json"),code=sha(Path(__file__)),purpose="Exploratory computational audit on the existing development panel. Group private sampled worlds when every candidate action has the same immediate king exposure, the same next private observation for our player after moving, or both. Report median and totals over all nonempty positions and those with at least 32 worlds. A one-ply grouping does not preserve opponent replies, long-term returns, CFR information sets or full strategic equivalence."))
        specs=[g["spec"] for g in read(SOURCE/"positions.json")]
        with ProcessPoolExecutor(max_workers=6) as pool:games=list(pool.map(group,specs))
        save(out/"positions.json",games)
        summary={}
        for a in ("native","expanded"):
            for minimum in (1,32):
                data=[r[a] for g in games for r in g["rows"] if r[a]["worlds"]>=minimum]
                summary[f"{a}-min{minimum}"]=dict(positions=len(data),totals={k:sum(r[k] for r in data) for k in data[0]},
                    medians={k:statistics.median(r[k] for r in data) for k in data[0]})
        save(out/"review.json",summary);print(summary,flush=True)

