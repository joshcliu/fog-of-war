"""Generate possible response histories using only a native actor's available roots."""
from collections import Counter
from copy import copy
import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import observation, outcome, position_key
from uniform_random import ObservationTracker
from benchmarks.branch_iteration.elite_precedent_study import feature
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read, save, sha
from research.observation_planner import compatible_boards, legal, sample


def score(end,side):
    return .5 if end[0]=="1/2-1/2" else float((end[0]=="1-0")==side)


def generate(history,native,fens,opponent,weights,p):
    side=history["side"]=="white"
    f=feature(history)
    menu=tuple(sorted(f["legal"]))
    probs=dict(zip(f["legal"],reference(f,weights),strict=True))
    prior=min(probs,key=lambda a:(-probs[a],a))
    candidates=sorted({native,prior})
    assert native in menu
    boards,excluded=compatible_boards(fens,f["view"],side,menu)
    digest=hashlib.sha256(json.dumps([history["observations"],history["ownMoves"]],sort_keys=True).encode()).hexdigest()
    key=lambda b:hashlib.sha256((digest+b.fen(en_passant="fen",promoted=True)).encode()).digest()
    boards=sorted(boards,key=key)[:p["maximumWorlds"]]
    rng=random.Random(digest)
    quantiles=[[(i+rng.random())/p["repliesPerWorld"] for i in range(p["repliesPerWorld"])] for b in boards]
    tracker=ObservationTracker(side)
    for t,v in enumerate(history["observations"]):
        tracker.observe(v)
        if str(t) in history["ownMoves"]:
            tracker.record_move(chess.Move.from_uci(history["ownMoves"][str(t)]))
    assert sorted(m.uci() for m in tracker.legal_moves())==list(menu)
    observations={}
    draws={}
    rejected=Counter()
    cache={}
    for a in candidates:
        counts=Counter()
        for b,qs in zip(boards,quantiles,strict=True):
            reps=Counter({position_key(b):1})
            post=b.copy(stack=False)
            post.push_uci(a)
            reps[position_key(post)]+=1
            first=observation(post,side)
            end=outcome(post,reps)
            if end:
                counts[(first,first,score(end,side))]+=len(qs)
                continue
            their_view=observation(post,not side)
            replies=legal(post)
            context=their_view,replies
            if context not in cache:
                cache[context]=opponent.probabilities(their_view,replies,not side,len(history["observations"]))
            for q in qs:
                child=post.copy(stack=False)
                child.push_uci(sample(cache[context],q))
                ledger=reps.copy()
                ledger[position_key(child)]+=1
                end=outcome(child,ledger)
                second=observation(child,side)
                if end:
                    counts[(first,second,score(end,side))]+=1
                    continue
                obs_key=(a,first,second)
                if obs_key not in observations:
                    fork=copy(tracker)
                    fork.record_move(chess.Move.from_uci(a))
                    fork.observe(first)
                    fork.observe(second)
                    observations[obs_key]=sorted(m.uci() for m in fork.legal_moves())
                if tuple(observations[obs_key])!=legal(child):
                    rejected[a]+=1
                    continue
                counts[(first,second,None)]+=1
        assert sum(counts.values())+rejected[a]==len(boards)*p["repliesPerWorld"]
        draws[a]=[dict(views=[v,w],points=y,count=n,legal=observations[(a,v,w)] if y is None else [])
                  for (v,w,y),n in counts.items()]
    return dict(native=native,prior=prior,draws=draws,worlds=len(boards),excluded=dict(excluded),
                incompatibleSuccessors=dict(rejected),privateInput=digest)


def run(path):
    p=read(path)
    choices=read(ROOT/p["query"])
    meta=read(ROOT/p["expertProtocol"])
    parent=ROOT/meta["discovery"]
    rollout=RolloutOpponent(ROOT/p["prior"])
    weights={k:v.astype(np.float64) for k,v in rollout.prior.weights.items()}
    rows={}
    for gid,record in choices.items():
        r=record[0]
        h=read(parent/gid/(r["side"]+"-private.json"))
        start=time.monotonic()
        row=generate(h,r["move"],r["roots"],rollout,weights,p)
        rows[gid]=dict(**row,seconds=time.monotonic()-start)
    assert len(rows)==60
    # Verify the recomputed native/prior menu only after generation.
    for c in meta["cases"].values():
        r=rows[c["id"]]
        assert r["prior"]==c["prior"] and r["native"]==c["policy"]["native"]
    out=ROOT/p["output"]
    save(out/"imagined-views.json", rows)
    save(out/"simulation.json",dict(positions=len(rows), casesWithWorlds=sum(bool(r["worlds"]) for r in rows.values()),
        rejectedSuccessors=sum(sum(r["incompatibleSuccessors"].values()) for r in rows.values()),
        source=sha(Path(__file__)), inputs=sha(ROOT/p["query"]), data=sha(out/"imagined-views.json")))


if __name__=="__main__":
    with compute_slot("generate physical outcomes from private event-search roots"):
        run(Path(sys.argv[1]).resolve())
