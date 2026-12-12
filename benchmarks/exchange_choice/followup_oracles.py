"""Postgame factorial diagnostic: which hidden input changes a follow-up forecast?"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.exchange_choice import followup_rollout as rollout
from benchmarks.submission_composition.study import read, save, sha

BASE="sketch5-private-followup-rollout-2026-11-18-v1"
STUDY="sketch5-followup-oracle-2026-11-18-v1"


def integrate(roots, first, reply, ply, model, policies):
    focal = ply%2 == 0
    predicted = likelihood = joint = 0.
    for fen,n in Counter(roots).items():
        weight=n/len(roots)
        root=rollout.Position(FowBoard(fen),focal)
        pos=root if root.points is not None else root.after(first)
        if pos.points is not None:
            likelihood += weight * (reply is None)
            continue
        menu, probabilities, _ = pos.distribution(model,ply+1,policies)
        for m,p in zip(menu, probabilities, strict=True):
            child=pos.after(m)
            value=0.
            if child.points is None:
                follow, probs, _ = child.distribution(model,ply+2,policies)
                value=sum(q for a,q in zip(follow,probs,strict=True)
                          if rollout.is_other_capture(child.board,a,child.last_capture))
            predicted += weight*p*value
            if m == reply:
                likelihood += weight*p
                joint += weight*p*value
    return [float(predicted),float(joint/likelihood) if likelihood else None,float(likelihood)]


def one(task):
    spec,selected = task
    ply=selected["ply"]
    trace=next(r for r in map(json.loads,(ROOT/spec["trace"]).read_text().splitlines()) if r["ply"]==ply)
    frames=read(ROOT/spec["replay"])["frames"]
    first=chess.Move.from_uci(trace["move"])
    assert first.uci()==frames[ply+1]["move"]
    reply=chess.Move.from_uci(frames[ply+2]["move"]) if ply+2 < len(frames) else None
    policies={}
    # The blind expectation is a sum over ALL replies. Only the diagnostic columns
    # conditioned on the observed reply read its identity inside integrate().
    sampled=integrate(trace["roots"],first,reply,ply,rollout.PLAYER,policies)
    actual=FowBoard()
    for f in frames[1:ply+1]:
        actual.push_uci(f["move"])
    true=integrate([actual.fen(en_passant="fen")],first,reply,ply,rollout.PLAYER,policies)
    assert true[1] is not None
    return dict(id=spec["id"],seed=spec["seed"],sampled=sampled,actual=true)


def register():
    path=ROOT/f"benchmarks/plans/{STUDY}.json"
    assert not path.exists() and not (ROOT/"results"/STUDY).exists()
    base=read(ROOT/"results"/BASE/"protocol.json")
    forecast=[s for s in base["cases"] if s["group"]=="forecast"]
    pins=dict(base["hashes"])
    for f in ("benchmarks/exchange_choice/followup_oracles.py",f"benchmarks/plans/{BASE}.json"):
        pins[f]=sha(ROOT/f)
    remote={k:base["remoteHashes"][k] for s in forecast for k in (s["trace"],s["replay"])}
    sealed=f"results/{BASE}/forecasts.json"
    remote[sealed]=sha(ROOT/sealed)
    plan=dict(id=STUDY,output="results/"+STUDY,model=base["model"],workers=24,resources=base["resources"],
              cases=forecast,selection=sealed,hashes=pins,remoteHashes=remote,
              protocol="Retrospective attribution on the same 70 game traces. Integrate ALL full-menu reply probabilities. Replace only starting boards, only the observed opposing response (Bayes-weight compatible roots by reply probability), or both. Hold both frozen private policies fixed. The seat taking the move only sees its private simulated legal menu. Include early endings. Report zero-likelihood cases; compare four arms on common support, resampling 35 independent seed families. The full-information interventions are postgame diagnoses, never playable. No change to the prior failed strength gate.")
    save(path,plan)


def run(plan):
    directory=ROOT/plan["output"]
    directory.mkdir(exist_ok=False)
    pins={**plan["hashes"],**plan["remoteHashes"]}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    sealed={r["id"]:r for r in read(ROOT/plan["selection"])}
    placement=hardware(plan)
    cpus={cpu for lane in placement["lanes"] for cpu in (lane[0],lane[2])}
    os.sched_setaffinity(0,cpus)
    workers=min(len(cpus),plan["workers"])
    save(directory/"resources.json",dict(workers=workers,placement=placement))
    with ProcessPoolExecutor(workers,initializer=rollout.init,initargs=(plan["model"],)) as pool:
        results=list(pool.map(one,[(s,sealed[s["id"]]) for s in plan["cases"]]))
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    save(directory/"conditions.json",results)
    save(directory/"receipt.json",dict(pins=len(pins),rows=len(results),conditions=sha(directory/"conditions.json"),
                                       protocol=sha(ROOT/f"benchmarks/plans/{STUDY}.json")))


def audit(plan):
    out=ROOT/plan["output"]
    receipt=read(out/"receipt.json")
    assert receipt["conditions"]==sha(out/"conditions.json") and receipt["protocol"]==sha(ROOT/f"benchmarks/plans/{STUDY}.json")
    assert all(sha(ROOT/k)==v for k,v in {**plan["hashes"],**plan["remoteHashes"]}.items())
    previous=ROOT/"results"/(BASE.replace("sketch5-","local-")+"-attribution.json")
    baseline={r["id"]:r for r in read(previous)["cases"]}
    cells=defaultdict(list)
    missing=[]
    parity=[]
    for r in read(out/"conditions.json"):
        ref=baseline[r["id"]]
        parity.append(abs(ref["reached"]-r["actual"][1]))
        if r["sampled"][1] is None:
            missing.append(r["id"])
            continue
        probs=[*r["sampled"][:2],*r["actual"][:2]]
        cells[r["seed"]].append([(p-ref["label"])**2 for p in probs])
    assert len(parity)==len(baseline)==receipt["rows"] and max(parity)<1e-5
    counts=np.array([len(v) for v in cells.values()])
    sums=np.array([np.sum(v,axis=0) for v in cells.values()])
    means=sums.sum(0)/counts.sum()
    ids=np.random.default_rng(140523).integers(len(counts),size=(20000,len(counts)))
    boot=sums[ids].sum(1)/counts[ids].sum(1)[:,None]
    report=dict(receipt=receipt,previous=sha(previous),postgameOnly=True,missingObservedReply=missing,
                families=len(cells),positions=int(counts.sum()),maxProbabilityDisagreement=max(parity),
                brier=dict(zip(("sampled","knowReply","knowBoard","knowBoth"),means.tolist())),
                improvement95={k:np.quantile(boot[:,0]-boot[:,i],[.025,.975]).tolist()
                               for k,i in (("knowReply",1),("knowBoard",2),("knowBoth",3))})
    dest=ROOT/"results"/(STUDY.replace("sketch5-","local-")+"-review.json")
    if dest.exists():assert read(dest)==report
    else:save(dest,report)
    print(json.dumps(report))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["register","run","audit"])
    stage=parser.parse_args().stage
    if stage=="register":
        register()
    else:
        with compute_slot("decompose private follow-up forecast errors"):
            (run if stage=="run" else audit)(read(ROOT/f"benchmarks/plans/{STUDY}.json"))
