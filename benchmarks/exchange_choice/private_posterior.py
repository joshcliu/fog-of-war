"""One-step hidden-board posterior conditioned on both of the mover's new observations."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import hashlib
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.exchange_choice import tactical_menu_study as study, followup_rollout as rollout,tactical_menus as tactics
from benchmarks.exchange_choice.terminal_rules_audit import referee_points
from benchmarks.submission_composition.study import read,save,sha

ID="sketch5-defensive-belief-update-2026-11-18-v1"
COHORTS=["sketch5-native-policy-games-2026-11-17-v2","sketch5-early-solve-games-2026-11-18-v1","sketch5-anytime-growth-games-2026-11-17-v4"]
ARMS=("unique","uniformMove","base","fitted")
ROLES="-pnbrqk"


def register():
    p=read(ROOT/f"benchmarks/plans/{study.ID}.json")
    e=read(ROOT/"benchmarks/plans/sketch5-exact-defensive-replies-2026-11-18-v1.json")
    seen=set()
    seeds=set()
    for files in p["training"]:
        d=[read(ROOT/s)["ownMoves"] for s in files]
        seen.add(tuple(d[i%2][str(i)] for i in range(12) if str(i) in d[i%2]))
    for s in p["test"]+e["test"]:
        seen.add(tuple(f["move"] for f in read(ROOT/s["replay"])["frames"][1:13]))
        seeds.add(s["seed"])
    test=[];remote={}
    for cohort in COHORTS:
        groups=defaultdict(list)
        for path in sorted((ROOT/"results"/cohort).glob("*/population-*/game/spec.json")):
            s=read(path);g=path.parent
            o=tuple(f["move"] for f in read(g/"replay.json")["frames"][1:13])
            groups[s["opponent"],s["seed"]].append((g,s,o))
        for (op,seed),pair in groups.items():
            if len(pair)!=2 or seed in seeds or any(o in seen or len(o)!=12 for _,_,o in pair):continue
            seeds.add(seed)
            for game,s,_ in pair:
                test.append(dict(game=str(game.relative_to(ROOT)),side=s["color"],seed=seed,cohort=cohort,opponent=op,
                                 trace=study.pin(game/"candidate.jsonl",remote),replay=study.pin(game/"replay.json",remote)))
    assert len(test)>=48
    coef=study.pin(ROOT/"results"/study.ID/"model.json",remote)
    scripts={**p["hashes"],str(Path(__file__).relative_to(ROOT)):sha(Path(__file__))}
    plan=dict(id=ID,output="results/"+ID,workers=32,resources={"maximumWorkers":16},seed=201623177,maximumRoots=128,
              test=test,model=study.MODEL,coefficients=coef,hashes=scripts,remoteHashes=remote,
              protocol=[
              "New role for the independently validated model: compare posterior beliefs at the NEXT real decision, once we have seen both the consequences of our own move and our opponent's move. Do not use this future evidence to select the starting action. New seed families and both colors, exclude previously used 12-ply training or transfer openings. Sample one turn by hash per phase 16-39,40-63,64-95, keep abstentions. Bound each initial search draw at 128 roots without replacement, identically for every arm.",
              "For each candidate root apply our recorded legal first move, require exact match to our next private observation, and expand ALL opponent legal replies. Simulated reply probabilities use only defender's private view and prior view with their own known castling rights. Retain only nonterminal successor boards that match our actual next-turn private view exactly. Deduplicate equivalent chess states including rights, en passant and halfmove count; sum matching trajectory probabilities. Compare uniform unique successor; uniform-root/uniform-legal-reply; frozen neural move probabilities; frozen neural plus the prefit private defensive correction. Normalize per reached decision. Report coverage, ESS, singleton sets and all unsupported histories. No recovery or claim of exhaustive root support.",
              "Seal all four posterior probability distributions on every hidden square before grading actual contents. Primary average per-decision multiclass Brier on all hidden squares for supported live positions with >=2 different hidden piece placements (as singleton sets cannot benefit from weights). Report all-supported comparisons, missing true placement and opponent king Brier when hidden. Resample seed families 20000 times on primary, keep cases paired. Require at least 24 informative families, positive 95% lower bound for reduction in hidden-square error versus both uniform-unique and frozen learned, no mean king-error regression versus frozen on hidden-king positions. Only a positive result qualifies a persistent-belief prototype. For an absent compatible board, all methods abstain. No telemetry labels or hidden squares enter inference, no game scores or uploads."
              ])
    save(ROOT/f"benchmarks/plans/{ID}.json",plan)
    print(len(test),Counter(s["cohort"] for s in test))


def estimate(roots,action,views,side,ply,coef):
    first=chess.Move.from_uci(action)
    policies={};cached={}
    boards={}
    for fen,occurrences in Counter(roots).items():
        root=rollout.Position(FowBoard(fen),side)
        assert root.board.turn==side and root.view(side)==views[0]
        if root.points is not None:continue
        pos=root.after(first)
        if pos.points is not None or pos.view(side)!=views[1]:continue
        menu,base,_=pos.distribution(rollout.PLAYER,ply+1,policies)
        key=pos.before,pos.view(not side),tuple(menu)
        if key not in cached:
            x=tactics.action_features(key[1],key[0],not side,menu)
            logits=x@coef+np.log(base)
            w=np.exp(logits-logits.max())
            cached[key]=.5*(base+w/w.sum())
        fitted=cached[key]
        b=pos.board
        for i,m in enumerate(menu):
            b.push(m)
            try:
                if observation(b,side)!=views[2] or referee_points(b,side) is not None:continue
                state=b.fen(en_passant="fen").rsplit(" ",1)[0]
                if state not in boards:
                    hidden="".join(b.piece_at(sq).symbol().lower() if b.piece_at(sq) else "-"
                                   for sq,ch in enumerate(views[2]) if ch=="?")
                    boards[state]=(hidden,np.zeros(3))
                boards[state][1][:]+=occurrences*np.array([1/len(menu),base[i],fitted[i]])
            finally:
                b.pop()
    if not boards:return dict(status="no compatible root successor")
    hidden=["".join(x) for x,_ in boards.values()]
    matrix=np.array([[1,*weights] for _,weights in boards.values()])
    matrix/=matrix.sum(axis=0)
    records={}
    # Group by placement for analysis while preserving the effect of different
    # rights and EP fields on the uniform-state control.
    for k,s in enumerate(hidden):
        if s not in records:records[s]=np.zeros(4)
        records[s]+=matrix[k]
    assert np.allclose(sum(records.values()),1.)
    return dict(status="sealed",states=len(boards),hiddenSquares=[i for i,ch in enumerate(views[2]) if ch=="?"],
                byHidden={s:p.tolist() for s,p in records.items()},ess=(1/(matrix**2).sum(axis=0)).tolist())


def one(task):
    s,private,seed,cap=task
    rows=list(map(json.loads,(ROOT/s["trace"]).read_text().splitlines()))
    records=[]
    for lo,hi in ((16,39),(40,63),(64,95)):
        info=dict(game=s["game"],seed=s["seed"],phase=lo)
        reached=[r for r in rows if lo<=r["ply"]<=hi]
        if not reached:
            records.append(dict(**info,status="no turn"));continue
        def key(r):return hashlib.sha256(f"{ID}/{s['game']}/{r['ply']}".encode()).digest()
        r=min(reached,key=key);i=r["ply"]
        if i+2>=len(private)-1:
            records.append(dict(**info,status="ended before next decision",ply=i));continue
        if r.get("source")!="search" or r.get("error") or not r.get("roots"):
            records.append(dict(**info,status="unavailable",ply=i));continue
        rng=np.random.default_rng(seed^int.from_bytes(key(r)[:8],"big"))
        order=rng.choice(len(r["roots"]),min(cap,len(r["roots"])),replace=False)
        roots=[r["roots"][j] for j in order]
        data=estimate(roots,r["move"],private[i:i+3],s["side"]=="white",i,study.COEF)
        records.append(dict(**info,ply=i,action=r["move"],roots=len(roots),**data))
    return records


def run(plan):
    out=ROOT/plan["output"];out.mkdir(exist_ok=False)
    pins={**plan["hashes"],**plan["remoteHashes"]}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    place=hardware(plan);cpus={c for lane in place["lanes"] for c in (lane[0],lane[2])}
    os.sched_setaffinity(0,cpus);workers=min(len(cpus),plan["workers"])
    save(out/"resources.json",dict(workers=workers,placement=place))
    save(out/"protocol.json",plan)
    def tasks():
        for s in plan["test"]:
            views=[f[s["side"]] for f in read(ROOT/s["replay"])["frames"]]
            yield s,views,plan["seed"],plan["maximumRoots"]
    with ProcessPoolExecutor(workers,initializer=study.init_fit,
                             initargs=(plan["model"],read(ROOT/plan["coefficients"])["coefficients"])) as pool:
        rows=[r for game in pool.map(one,tasks()) for r in game]
    save(out/"posteriors.json",rows)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    save(out/"receipt.json",dict(pins=len(pins),protocol=sha(out/"protocol.json"),posteriors=sha(out/"posteriors.json")))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("stage",choices=("register","run"))
    if ap.parse_args().stage=="register":register()
    else:
        with compute_slot("one-step observation-conditioned hidden-world update"):run(read(ROOT/f"benchmarks/plans/{ID}.json"))
