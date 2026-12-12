"""Measure charged time and action stability on genuine first empty turns on fresh game histories."""
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.suffix_witness.banked_recovery import events,follow
from benchmarks.suffix_witness.streaming_probe import advance_until
from benchmarks.suffix_witness.probe_v3 import audit_witness
from benchmarks.suffix_witness.agreement import decision


def run_case(task):
    import chess
    import fow_rust as native
    p,c=task
    assert Path(native.__file__).resolve().is_relative_to(ROOT/p["nativeBuild"]/"native")
    request=read(ROOT/c["private"])
    white=request["side"]=="white"
    views=request["observations"]
    seed=c["seed"]
    folder=ROOT/p["output"]/c["id"]
    folder.mkdir(exist_ok=False)
    start=time.monotonic()
    cap=min(request["clock"]/3,max(0.,request["clock"]-2.25))
    stop=start+cap-.10
    ledger=events(views,request["ownMoves"],white)
    cp=request["checkpointPly"]
    q=native.BoundedBelief([chess.STARTING_FEN],white,262144,seed)
    for ev in ledger[:cp]:
        q.append(*ev)
        advance_until(q,stop)
        if not q.finished() or q.stats()[4] or not q.size():
            break
    valid=q.endpoint()==cp and q.finished() and not q.stats()[4] and q.size()==request["checkpointWorlds"]
    if valid:
        cursor=q.fork_exact_witness(seed+100000)
    else:
        cp=0
        cursor=native.StreamingWitness([chess.STARTING_FEN],white,seed+100000,64,32)
    for ev in ledger[cp:]:
        cursor.append(*ev)
    cache={}; layers=[]; early=None
    # Stop exploring before the absolute deadline to leave a tactical scoring reserve.
    search_end=stop-min(.8,.05*cap)
    seen=set(); policy_seconds=0.
    for target in (4,8,16,32):
        while not cursor.finished() and cursor.size()<target and time.monotonic()<search_end:
            cursor.advance(max(0.,min(.002,search_end-time.monotonic())),256)
        witnesses=cursor.witnesses()
        roots=frozenset(w[0] for w in witnesses)
        if roots and roots!=seen:
            assert seen<=roots
            before_score=time.monotonic()
            report=decision(witnesses,views[-1],request["legal"],request["original"],cache,stop)
            policy_seconds+=time.monotonic()-before_score
            if report is not None and time.monotonic()<stop:
                layer=dict(seconds=time.monotonic()-start,report=report,witnesses=witnesses)
                layers.append(layer)
                if early is None and report["agreed"]:
                    early=len(layers)-1
            seen=roots
        if cursor.finished() or cursor.size()>=32 or time.monotonic()>=search_end:
            break
    elapsed=time.monotonic()-start
    assert elapsed<=cap and cursor.endpoint()==len(ledger)-cp
    latest=len(layers)-1 if layers else None
    chosen=latest if early is None else early
    save(folder/"sealed.json",dict(layers=layers,chosen=chosen,latest=latest,early=early,seconds=elapsed,
                                   cap=cap,checkpoint=cp,verifiedCheckpoint=valid))
    unique={w[0]:w for layer in layers for w in layer["witnesses"]}
    for witness in unique.values():
        audit_witness(witness,views[cp:],ledger[cp:],white)
    future=read(ROOT/c["follow"])
    summary={}
    for name,i in (("early",chosen),("full",latest)):
        layer=layers[i] if i is not None else None
        fens=[w[0] for w in layer["witnesses"]] if layer else []
        summary[name]=dict(move=layer["report"]["choice"]["move"] if layer else request["original"],
                           verifiedWorlds=len(fens),charged=layer["seconds"] if name=="early" and early is not None else elapsed,
                           descendants=[s["worlds"] for s in follow(fens,future,white,seed,native)])
    result=dict(case=c["id"],cohort=c["cohort"],mode=request["mode"],agreed=early is not None,
                audited=len(unique),availableFuture=len(future),early=summary["early"],full=summary["full"],
                policySeconds=policy_seconds,
                saved=summary["full"]["charged"]-summary["early"]["charged"],
                conservativeSaved=max(0.,summary["full"]["charged"]-summary["early"]["charged"]-policy_seconds))
    save(folder/"result.json",result)
    return result


def main(path):
    p=read(path)
    for name,h in {**p["hashes"],**p["remoteHashes"]}.items():assert sha(ROOT/name)==h,name
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    sys.path.insert(0,str(ROOT/p["nativeBuild"]/"native"))
    workers=min(4,len(os.sched_getaffinity(0)),len(p["cases"]))
    with ProcessPoolExecutor(workers) as pool:
        rows=list(pool.map(run_case,[(p,c) for c in p["cases"]]))
    save(out/"result.json",dict(cases=rows,workers=workers,verified=sum(r["audited"] for r in rows)))

if __name__=="__main__":
    with compute_slot("test published tactical agreement against continuing the same replay cursor"):
        main(Path(sys.argv[1]))
