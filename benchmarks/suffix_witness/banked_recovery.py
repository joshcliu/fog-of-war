"""Time one cold private-history rescue per game and measure how long its recovered support lasts."""
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.suffix_witness.probe_v3 import audit_witness, event
from benchmarks.suffix_witness.streaming_probe import advance_until


def events(views, own, white, offset=0):
    return [event(a,b,white,(ply%2==1)==white,own.get(str(ply)))
            for ply,(a,b) in enumerate(zip(views,views[1:]),start=1+offset)]


def follow(fens, data, white, seed, native):
    if not fens:
        return []
    queue = native.BoundedBelief(fens,white,262144,seed)
    reports = []
    for segment in data:
        start = time.monotonic()
        for item in events(segment["views"],segment["own"],white,segment["fromPly"]):
            queue.append(*item)
        advance_until(queue,start+.75)
        reports.append(dict(ply=segment["fromPly"]+2,worlds=queue.size(),complete=queue.finished(),
                            elapsed=time.monotonic()-start))
    return reports


def run_case(task):
    p,spec = task
    import chess
    import fow_rust as native
    assert Path(native.__file__).resolve().is_relative_to(ROOT/p["nativeBuild"]/"native")
    private = read(ROOT/spec["private"])
    out = ROOT/p["output"]/spec["id"]
    out.mkdir(exist_ok=False)
    white = private["side"]=="white"
    views = private["observations"]
    t = len(views)-1
    cp = private["checkpointPly"]
    seed = spec["seed"]
    # Include cold prefix rebuild, forking, suffix append, and extracting roots in the bank.
    started = time.monotonic()
    cap = min(private["clock"]/3., max(0.,private["clock"]-2.25))
    end = started+max(0.,cap-.10)
    short_end = min(end,started+.75)
    ledger = events(views,private["ownMoves"],white)
    q = native.BoundedBelief([chess.STARTING_FEN],white,262144,seed)
    for ev in ledger[:cp]:
        q.append(*ev)
        advance_until(q,end)
        if not q.finished() or q.stats()[4] or not q.size():
            break
    verified = q.endpoint()==cp and q.finished() and not q.stats()[4] and q.size()==private["checkpointWorlds"]
    if verified:
        w = q.fork_exact_witness(seed+100000)
    else:
        cp = 0
        w = native.StreamingWitness([chess.STARTING_FEN],white,seed+100000,64,32)
    for ev in ledger[cp:]:
        w.append(*ev)
    ready = time.monotonic()-started
    short = []
    if time.monotonic()<short_end:
        advance_until(w,short_end,32)
        short = w.witnesses()
    cheap_elapsed = time.monotonic()-started
    milestones = {}
    while not w.finished() and w.size()<32 and time.monotonic()<end:
        w.advance(max(0.,min(.005,end-time.monotonic())),4096)
        for n in (1,4,8,32):
            if w.size()>=n:
                milestones.setdefault(str(n),time.monotonic()-started)
    long = w.witnesses()
    elapsed = time.monotonic()-started
    assert elapsed<=cap and w.endpoint()==t-cp
    assert set(x[0] for x in short)<=set(x[0] for x in long)
    save(out/"sealed.json",dict(checkpointPly=cp,checkpointVerified=verified,cap=cap,
         chargedPreparation=ready,shortPointElapsed=cheap_elapsed,elapsed=elapsed,
         finished=w.finished(),milestonesAfterShort=milestones,short=short,burst=long))
    for witness in long:
        audit_witness(witness,views[cp:],ledger[cp:],white)
    # Only now open the observed continuation, holding the actual future own moves fixed.
    future = read(ROOT/spec["follow"])
    groups = {}
    for label, witnesses in (("short",short),("burst",long)):
        fens = [x[0] for x in witnesses]
        groups[label] = dict(worlds=len(fens),ancestors=len({x[1] for x in witnesses}),
                             follow=follow(fens,future,white,seed,native))
    result = dict(case=spec["id"], seed=seed, cohort=spec["cohort"],ply=t, mode=private["mode"],
                  seconds=elapsed,cap=cap,preparation=ready, checkpointPly=cp,
                  short=groups["short"],burst=groups["burst"],followAvailable=len(future))
    save(out/"result.json",result)
    return result


def main(file):
    p=read(file)
    for name,expected in {**p["remoteHashes"],**p["hashes"]}.items():
        assert sha(ROOT/name)==expected,name
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    sys.path.insert(0,str(ROOT/p["nativeBuild"]/"native"))
    workers=min(4,len(os.sched_getaffinity(0)),len(p["cases"]))
    with ProcessPoolExecutor(workers) as pool:
        rows=list(pool.map(run_case,[(p,s) for s in p["cases"]]))
    def report(items):
        labels={}
        for a in ("short","burst"):
            labels[a]=dict(rescued=sum(r[a]["worlds"]>0 for r in items),
                eightWorlds=sum(r[a]["worlds"]>=8 for r in items),
                persistedTwo=sum(len(r[a]["follow"])>=2 and all(x["worlds"] for x in r[a]["follow"][:2]) for r in items))
        gain=labels["burst"]["persistedTwo"]-labels["short"]["persistedTwo"]
        return dict(cases=len(items),followTwoAvailable=sum(r["followAvailable"]>=2 for r in items),
                    arms=labels,extraPersistent=gain,totalChargedSeconds=sum(r["seconds"] for r in items))
    by={g:report([r for r in rows if r["cohort"]==g]) for g in ("discovery","replication")}
    passed=all(s["extraPersistent"]>=1 for s in by.values()) and sum(s["extraPersistent"] for s in by.values())>=3
    save(out/"result.json",dict(byCohort=by,passedMechanism=passed,workers=workers,cases=rows,
                                checkedWitnessPaths=sum(r["burst"]["worlds"] for r in rows)))
    print(by,passed,flush=True)


if __name__=="__main__":
    with compute_slot("banked-clock private recovery at the first empty turn per release game"):
        main(Path(sys.argv[1]))
