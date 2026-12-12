"""Pair timed choices per position on pinned physical cores and grade sealed reference moves."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import os
from pathlib import Path
from statistics import mean, median
import sys
from time import monotonic, process_time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.strategic_options.anytime_history import COMPLETE
from benchmarks.strategic_options.history_plans import tracker, root_weights, weighted_solver
from benchmarks.strategic_options.parallel_reserve import ParallelReserve
from benchmarks.strategic_options.policy import Options, safe_menu
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, save, sha


def lane_job(job):
    cpus, batch, plan = job
    os.sched_setaffinity(0,{cpus[0]})
    library = ROOT/plan["library"]
    engines = [Options(library,*model_paths()) for _ in range(2)]
    # Initialize shared native lookup tables before allowing the second thread to enter the library.
    first = batch[0][1]
    engines[0].profile(first["row"]["roots"],first["views"][-1],[first["row"]["move"]],monotonic()+8.)
    player = ParallelReserve(*engines, backup_cpu=cpus[2])
    rows = []
    try:
        for i, case, gold in batch:
            r, views = case["row"], case["views"]
            prior = tracker(case["side"]=="white")
            for view in views[:-2]: prior.observe(view)
            measured = {}
            tables = {}
            for label in (("fixed","parallel") if i%2==0 else ("parallel","fixed")):
                hist = deepcopy(prior)
                cpu = process_time()
                start = monotonic()
                for view in views[-2:]: hist.observe(view)
                rec, table, source, full_reason = player.decide(r,views[-1],hist,start+.25,label=="parallel")
                elapsed = monotonic()-start
                player.finish()   # Charge any remaining background work; exclude it from response latency.
                assert rec["move"]==r["move"] or rec["move"] in safe_menu(r)
                ok = source!="native" and elapsed<=.26
                measured[label] = dict(move=rec["move"],reason=rec["reason"],fullReason=full_reason,source=source,
                                       complete=ok,seconds=elapsed,cpu=process_time()-cpu)
                tables[label] = table
            for view in views[-2:]: prior.observe(view)
            solver = weighted_solver(engines[0],root_weights(prior,r["roots"]))
            ref, full = solver.decide(r,views[-1],monotonic()+12.)
            assert ref["move"]==gold["move"] and ref["reason"]==gold["reason"] and ref["reason"] in COMPLETE
            assert ref["values"].keys()==gold["values"].keys()
            assert all(abs(v-gold["values"][k])<1e-9 for k,v in ref["values"].items())
            for label, arm in measured.items():
                if arm["source"]=="full": assert arm["move"]==ref["move"] and tables[label]==full
                m=arm["move"]
                if arm["source"]=="eight" and m in full and m in tables[label]:
                    small=tables[label][m]
                    arm["coveredMass"]=sum(w for v,(_,w) in full[m].items() if v in small)
                    arm["differentMass"]=sum(w for v,(uci,w) in full[m].items() if v in small and small[v][0]!=uci)
            rows.append(dict(index=i,game=case["game"],side=case["side"],ply=r["ply"],seed=case["seed"],
                             legalNative=r["move"],reference=ref["move"],roots=len(r["roots"]),**measured))
    finally:
        player.close()
    return rows


def score(rows):
    n = len(rows)
    changed = [r for r in rows if r["legalNative"]!=r["reference"]]
    misses = [r for r in rows if not r["fixed"]["complete"]]
    arms = {}
    for label in ("fixed","parallel"):
        arms[label] = dict(complete=sum(r[label]["complete"] for r in rows),
            exact=sum(r[label]["move"]==r["reference"] for r in rows),
            exactOnChanges=sum(r[label]["move"]==r["reference"] for r in changed),
            exactOnMisses=sum(r[label]["move"]==r["reference"] for r in misses),
            returnedSmall=sum(r[label]["source"]=="eight" and r[label]["complete"] for r in rows),
            meanCPU=mean(r[label]["cpu"] for r in rows),medianSeconds=median(r[label]["seconds"] for r in rows),
            late=sum(r[label]["seconds"]>.26 for r in rows))
    a,b=arms["parallel"],arms["fixed"]
    passed=(a["complete"]>=.9*n and a["returnedSmall"]>=6 and a["exact"]>=max(b["exact"],.9*n)
            and len(changed)>=6 and a["exactOnChanges"]>=.75*len(changed)
            and a["exactOnMisses"]-b["exactOnMisses"]>=2)
    return dict(passed=passed,arms=arms,positions=n,fullChanges=len(changed),fixedMisses=len(misses))


def main(path):
    p=read(path); out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    pins={**p["hashes"],**p["remoteHashes"]}
    assert all(sha(ROOT/k)==h for k,h in pins.items())
    save(out/"pins.json",pins)
    cases, gold = [read(ROOT/p[k]) for k in ("fixtures","reference")]
    batch=list(zip(range(len(cases)),cases,gold,strict=True))
    hw=hardware(p["resources"],min(16,len(batch)))
    save(out/"hardware.json",hw)
    lanes=hw["lanes"]
    with ProcessPoolExecutor(max_workers=len(lanes)) as pool:
        jobs=[(lane,batch[i::len(lanes)],p) for i,lane in enumerate(lanes)]
        for i,records in enumerate(pool.map(lane_job,jobs)):
            save(out/f"lane-{i:02d}.json",records)
    rows=sorted((r for f in out.glob("lane-*.json") for r in read(f)),key=lambda r:r["index"])
    assert [r["index"] for r in rows]==list(range(len(batch)))
    assert all(sha(ROOT/k)==h for k,h in pins.items())
    result=score(rows)
    save(out/"review.json",result)
    print(result,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(); parser.add_argument("--plan",type=Path,required=True)
    with compute_slot("two-core reserve planner paired replay qualification"):
        main(parser.parse_args().plan)
