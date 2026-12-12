"""Compare independently clocked recovery attempts on fresh private transcripts."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import os
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.suffix_witness.agreement_study import run_case as full_case
from benchmarks.suffix_witness.banked_recovery import events
from benchmarks.suffix_witness.streaming_probe import advance_until
from benchmarks.suffix_witness.probe_v3 import audit_witness
from benchmarks.emergency_portfolio.policy import cheap_move, evaluate, replacement


def qualify():
    groups = [["a","b"],["c","d"]]
    def make():
        return {fen: {"base":(0,0),"switch":(0,2),"tied":(0,2)} for fen in "abcd"}
    table=make()
    assert replacement(groups,table,"base")["move"]=="switch"
    for fen in "cd":
        table[fen]["switch"]=(0,-2)
        table[fen]["tied"]=(0,.5)
    assert replacement(groups,table,"base") is None
    table=make()
    for move in ("switch","tied"):
        table["a"][move]=(1,90)
    assert replacement(groups,table,"base") is None
    assert replacement([["a","b","c"],["d"]],make(),"base") is None


def attempt(request, seed, native):
    import chess
    start = time.monotonic()
    baseline, complete, baseline_seconds = cheap_move(request)
    clock = request["clock"]
    cap = min(clock/3, max(0.,clock-2.25))
    deadline = start + min(cap, 16.) - .10
    empty_deadline = min(deadline, start + clock/12 - .10, start + 8. - .10)
    views = request["observations"]
    side = request["side"]=="white"
    ledger = events(views,request["ownMoves"],side)
    cp = request["checkpointPly"]
    pool = native.BoundedBelief([chess.STARTING_FEN],side,262144,seed)
    for evt in ledger[:cp]:
        if time.monotonic() >= empty_deadline:
            break
        pool.append(*evt)
        advance_until(pool, empty_deadline)
        if not pool.finished() or pool.stats()[4] or not pool.size():
            break
    valid = pool.endpoint()==cp and pool.finished() and not pool.stats()[4] and pool.size()==request["checkpointWorlds"]
    if valid:
        cursor=pool.fork_exact_witness(seed+100000)
    else:
        cp=0
        cursor=native.StreamingWitness([chess.STARTING_FEN],side,seed+100000,64,32)
    for evt in ledger[cp:]:
        cursor.append(*evt)
    assert cursor.endpoint()==len(ledger)-cp
    cache={}
    certified=None
    milestones=[]
    first_support=None
    selected_support=[]
    for target in (1,4,8,16,32):
        stop = empty_deadline if first_support is None else deadline
        while time.monotonic()<stop and not cursor.finished() and cursor.size()<target:
            cursor.advance(max(0., min(.002,stop-time.monotonic())),256)
        witnesses=cursor.witnesses()
        if witnesses and first_support is None:
            first_support=time.monotonic()-start
        if len(witnesses)>=4 and time.monotonic()<deadline:
            certified=evaluate(witnesses,request,cache,baseline,deadline)
            if time.monotonic()>=deadline:
                certified=None
        milestones.append(dict(target=target, worlds=len(witnesses), seconds=time.monotonic()-start))
        selected_support=witnesses
        if certified or cursor.finished() or time.monotonic()>=stop:
            break
    elapsed=time.monotonic()-start
    action=certified["move"] if certified else baseline
    assert action in request["legal"] and elapsed<=min(16.,cap)
    # All receipts are frozen before any next observation or true-position audit.
    return dict(cheap=baseline, cheapSeconds=baseline_seconds, cheapComplete=complete,
                selected=action, certified=certified, charged=elapsed, cap=cap, firstSupport=first_support,
                checkpointPly=cp, checkpointVerified=valid, milestones=milestones, witnesses=selected_support)


def worker(task):
    import fow_rust as native
    plan,spec,index=task
    assert Path(native.__file__).resolve().is_relative_to(ROOT/plan["nativeBuild"]/"native")
    req=read(ROOT/spec["private"])
    # Alternate execution order so the second method does not systematically get a warm host.
    if index%2==0:
        fast=attempt(req,spec["seed"],native)
    full=full_case((plan,spec))
    if index%2:
        fast=attempt(req,spec["seed"],native)
    folder=ROOT/plan["output"]/spec["id"]
    save(folder/"portfolio.json",fast)
    white=req["side"]=="white"
    ledger=events(req["observations"],req["ownMoves"],white)
    cp=fast["checkpointPly"]
    for w in fast["witnesses"]:
        audit_witness(w,req["observations"][cp:],ledger[cp:],white)
    return dict(id=spec["id"],cohort=spec["cohort"],original=req["original"],
                cheap=fast["cheap"],cheapComplete=fast["cheapComplete"],cheapSeconds=fast["cheapSeconds"],
                portfolio=fast["selected"],portfolioSeconds=fast["charged"],worlds=len(fast["witnesses"]),
                full=full["full"]["move"],fullSeconds=full["full"]["charged"],fullWorlds=full["full"]["verifiedWorlds"])


def main(path):
    plan=read(path)
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        pins={**plan["hashes"],**plan["remoteHashes"]}
        for f,h in pins.items(): assert sha(ROOT/f)==h,f
        qualify()
        save(out/"mechanics.json",dict(passed=True,tests=["two agreeing families","tie breaking","family disagreement","exposure veto","one small family"]))
        sys.path.insert(0,str(ROOT/plan["nativeBuild"]/"native"))
        workers=min(4,len(os.sched_getaffinity(0)),len(plan["cases"]))
        save(out/"hardware.json",dict(workers=workers,affinity=sorted(os.sched_getaffinity(0)),load=os.getloadavg()))
        with ProcessPoolExecutor(workers) as executor:
            rows=list(executor.map(worker,[(plan,s,i) for i,s in enumerate(plan["cases"])]))
        for f,h in pins.items(): assert sha(ROOT/f)==h,f
        save(out/"choices.json",rows)


if __name__=="__main__":
    main(Path(sys.argv[1]))
