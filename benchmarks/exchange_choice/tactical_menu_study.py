"""Train on search-generated replies, then seal and score tactical-menu forecasts."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.exchange_choice import followup_rollout as rollout
from benchmarks.exchange_choice import reply_support, tactical_menus as tactics
from benchmarks.exchange_choice.terminal_rules_audit import referee_points
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-tactical-reply-menus-2026-11-18-v1"
MODEL = "results/local-full-menu-search-fit-2026-11-16-v1/player.json"
TEACHER = "results/sketch5-private-teacher-2026-11-14-v2"
COHORTS = ["sketch5-sighting-recovery-fixed-host-2026-11-17-v1","sketch5-residual-clock-origins-2026-11-17-v1",
           "sketch5-native-persistent-opponent-2026-11-16-v2"]
ARMS = ("uniform","base","fitted","baseFour","baseGrouped","fittedFour","fittedGrouped")


def pin(path, pins):
    name = str(path.relative_to(ROOT))
    pins[name] = sha(path)
    return name


def register():
    index = ROOT/TEACHER/"protocol.json"
    remote = {}
    pin(index,remote)
    train = []
    openings = set()
    for spec in read(index)["games"]:
        if spec["split"] != "train" or spec["opponent"] != "selfplay":
            continue
        folder = index.parent/f"game-{spec['index']:04d}"
        sides = [pin(folder/(color+"-private.json"),remote) for color in ("white","black")]
        own = [read(ROOT/p)["ownMoves"] for p in sides]
        openings.add(tuple(own[i%2][str(i)] for i in range(12) if str(i) in own[i%2]))
        train.append(sides)
    assert len(train)==288
    test = []
    excluded = []
    for cohort in COHORTS:
        groups = defaultdict(list)
        for spec_path in sorted((ROOT/"results"/cohort).glob("*/population-*/game/spec.json")):
            spec = read(spec_path)
            frames = read(spec_path.parent/"replay.json")["frames"]
            opening = tuple(f["move"] for f in frames[1:13])
            groups[spec["opponent"],spec["seed"]].append((spec_path, spec, opening))
        for (op,seed), pair in groups.items():
            assert len(pair)==2
            if any(o in openings or len(o)<12 for _,_,o in pair):
                excluded.append([cohort,op,seed])
                continue
            for file,spec,_ in pair:
                folder=file.parent
                test.append(dict(game=str(folder.relative_to(ROOT)),opponent=op,seed=seed,side=spec["color"],cohort=cohort,
                                 replay=pin(folder/"replay.json",remote),trace=pin(folder/"candidate.jsonl",remote)))
    code=["benchmarks/exchange_choice/"+s+".py" for s in ("tactical_menus","tactical_menu_study","followup_rollout",
            "reply_support","terminal_rules_audit","learned_choice")]
    code.extend(["benchmarks/compute_slot.py","benchmarks/continuation_value/study_v3.py","research/full_menu_player.py",
                 "benchmarks/submission_composition/study.py","vendor/mit-starter/referee.py",
                 "vendor/mit-starter/uniform_random.py",MODEL])
    plan=dict(id=ID,output="results/"+ID,model=MODEL,training=train,test=test,excludedTestPairs=excluded,
              workers=32,resources=dict(maximumWorkers=16),draws=4,roots=32,seed=196003121,hashes={k:sha(ROOT/k) for k in code},
              remoteHashes=remote,protocol=[
              "Train a multinomial correction to the frozen private reply model on authentic eligible native search moves from 288 teacher train games, both sides, plies 16 to 95 sampled every eight plies per side. Features compare king and material under attack by seen pieces before and after each legal action on the defender's private board, treating unknown ray blockers as open and as opaque. Include capture value, newly visible captured target, newly exposed undefended mover, and promotion. 160 full-batch updates of size 1 and ridge penalty 0.03. Mix fitted and original move probabilities equally. No training on transfer outcomes.",
              "Transfer candidates face four opposing styles. Remove both colors of a seed if either 12-ply opening is in training. Hash-pick a turn in each of three phases 16-39,40-63,64-95, including unsearched turns as reported abstentions. Between one and 32 native roots per decision, selected without replacement using the same draws for all arms. Apply the actual first move. Model opponent moves from just their simulated private legal menu, with no access to recipient's future view. Group the resulting future observations by exact capturable enemy roles and squares, including en passant, an empty class and three terminal-point classes. Do not merge different terminal outcomes.",
              "Compare exact distributions for the frozen legal policy, calibrated policy, and uniform reply. For four-reply budgets per live root compare systematic UCI-ordered draws to stratifying on tactical menu under each policy. The latter reserves separate slots for the three most probable classes and samples the remaining mass proportional to probability; at <=4 classes, allocate all classes at least once. Root mass remains fixed. Report precomputation and selection time; equal draw counts do not imply equal wall time. Seal all transfer predictions before reading labels.",
              "Primary multiclass Brier on ALL eligible decisions, including terminal and unsupported outcomes. Bootstrap original seed families 20000 times. Require positive lower endpoint on fittedGrouped versus baseFour and versus uniform, nonnegative difference against baseFour in every opponent, at least 32 families, and positive lower endpoint for exact fitted versus exact frozen before a learned playing test. Evaluate baseGrouped separately: if it beats baseFour with positive lower bound and nonnegative gain in each opponent, it earns a standalone matched-wall-clock decision test even if fitting fails. Forecasts alone do not qualify match play."
              ])
    path=ROOT/f"benchmarks/plans/{ID}.json"
    assert not path.exists() and not (ROOT/plan["output"]).exists()
    save(path,plan)
    print(len(test),len(excluded),len(remote))


def dataset(paths):
    examples=[]
    for file in paths:
        side=read(ROOT/file)
        white=side["side"]=="white"
        tracker=ObservationTracker(white)
        for i,view in enumerate(side["observations"]):
            tracker.observe(view)
            if str(i) not in side["ownMoves"]:
                continue
            played=chess.Move.from_uci(side["ownMoves"][str(i)])
            if 16<=i<96 and i%8==int(not white) and side["decisions"][str(i)]["targetEligible"]:
                probs=reply_support.distribution(tracker,i)
                menu=[chess.Move.from_uci(m) for m in probs]
                assert set(probs)==set(side["decisions"][str(i)]["legal"])
                features=tactics.action_features(view,tracker.previous,white,menu)
                examples.append((features,np.log(list(probs.values())),menu.index(played)))
            tracker.record_move(played)
    return examples


def fit(examples):
    x=np.concatenate([s[0] for s in examples])
    base=np.concatenate([s[1] for s in examples])
    sizes=np.array([len(s[0]) for s in examples])
    starts=np.r_[0,np.cumsum(sizes)[:-1]]
    target=starts+np.array([s[2] for s in examples])
    observed=x[target].mean(axis=0)
    coef=np.zeros(x.shape[1])
    def loss_grad():
        z=base+x@coef
        z-=np.repeat(np.maximum.reduceat(z,starts),sizes)
        w=np.exp(z)
        p=w/np.repeat(np.add.reduceat(w,starts),sizes)
        return float(-np.mean(np.log(p[target]))), x.T@p/len(examples)-observed
    initial,_=loss_grad()
    for _ in range(160):
        _,grad=loss_grad()
        coef-=grad+.03*coef
    final,_=loss_grad()
    return dict(coefficients=coef.tolist(),examples=len(examples),trainingNllBefore=initial,trainingNllAfter=final)


def init_fit(model,coef):
    rollout.init(model)
    global COEF
    COEF=np.array(coef)


def sums(agg,keys,indices,world):
    for i,p in indices:
        agg[keys[i]]+=float(p*world)


def forecasts(row, seed, coef, root_limit, draws):
    start=time.perf_counter()
    result={a:Counter() for a in ARMS}
    ply=row["ply"]
    side=ply%2==0
    rng=np.random.default_rng(seed)
    all_roots=row["roots"]
    chosen=rng.choice(len(all_roots),min(len(all_roots),root_limit),replace=False)
    roots=[all_roots[i] for i in chosen]
    first=chess.Move.from_uci(row["move"])
    policies={}
    adjusted={}
    # Shared identical quantiles on worlds with the same reply menus.
    offsets=rng.random(draws)
    quantiles=(np.arange(draws)+offsets[0])/draws
    live=0
    groups_seen=0
    edges=0
    for fen,n in Counter(roots).items():
        b=FowBoard(fen)
        assert b.turn==side and first in fow_moves(b)
        node=rollout.Position(b,side)
        if node.points is None:
            node=node.after(first)
        w=n/len(roots)
        if node.points is not None:
            key=tactics.menu_key(node.board,node.points)
            for dist in result.values():
                dist[key]+=w
            continue
        menu,frozen,_=node.distribution(rollout.PLAYER,ply+1,policies)
        view=node.view(not side)
        ident=node.before,view,tuple(menu)
        if ident not in adjusted:
            x=tactics.action_features(view,node.before,not side,menu)
            logits=x@coef+np.log(frozen)
            p=np.exp(logits-logits.max())
            adjusted[ident]=.5*(p/p.sum()+frozen)
        fitted=adjusted[ident]
        keys=[]
        for m in menu:
            child=node.after(m)
            keys.append(tactics.menu_key(child.board,child.points))
        groups_seen+=n*len(set(keys)); edges+=n*len(keys); live+=n
        sums(result["uniform"],keys,enumerate(np.full(len(keys),1/len(keys))),w)
        for arm,probs in (("base",frozen),("fitted",fitted)):
            sums(result[arm],keys,enumerate(probs),w)
            cdf=np.cumsum(probs);cdf[-1]=1.
            selected=[(int(i),1/draws) for i in np.searchsorted(cdf,quantiles,side="right")]
            sums(result[arm+"Four"],keys,selected,w)
            grouped=tactics.representatives(keys,probs,offsets)
            sums(result[arm+"Grouped"],keys,grouped,w)
    assert all(abs(sum(dist.values())-1)<1e-7 for dist in result.values())
    return dict(forecasts=result,rootCount=len(roots),liveRoots=live,totalMenus=groups_seen,totalEdges=edges,
                seconds=time.perf_counter()-start)


def evaluate_game(task):
    spec,seed,limit,draws=task
    rows=list(map(json.loads,(ROOT/spec["trace"]).read_text().splitlines()))
    records=[]
    for lo,hi in ((16,39),(40,63),(64,95)):
        phase=[r for r in rows if lo<=r["ply"]<=hi]
        meta=dict(game=spec["game"],seed=spec["seed"],opponent=spec["opponent"],phase=lo)
        if not phase:
            records.append(dict(**meta,status="no turn"))
            continue
        def rank(r):
            return sha256(f"{ID}/{spec['game']}/{r['ply']}".encode()).digest()
        r=min(phase,key=rank)
        if r.get("source")!="search" or r.get("error") or not r.get("roots"):
            records.append(dict(**meta,status="unavailable",ply=r["ply"]))
            continue
        data=forecasts(r,seed^int.from_bytes(rank(r)[:8],"big"),COEF,limit,draws)
        records.append(dict(**meta,status="sealed",ply=r["ply"],move=r["move"],**data))
    return records


def run(plan):
    directory=ROOT/plan["output"]
    directory.mkdir(exist_ok=False)
    pins={**plan["remoteHashes"],**plan["hashes"]}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    place=hardware(plan)
    cpus={c for lane in place["lanes"] for c in (lane[0],lane[2])}
    os.sched_setaffinity(0,cpus)
    workers=min(len(cpus),plan["workers"])
    save(directory/"protocol.json",plan)
    save(directory/"resources.json",dict(workers=workers,placement=place,blas=os.environ.get("OPENBLAS_NUM_THREADS")))
    with ProcessPoolExecutor(workers,initializer=reply_support.start,initargs=(plan["model"],)) as pool:
        examples=[r for part in pool.map(dataset,plan["training"]) for r in part]
    model=fit(examples)
    save(directory/"model.json",model)
    with ProcessPoolExecutor(workers,initializer=init_fit,initargs=(plan["model"],model["coefficients"])) as pool:
        records=[r for group in pool.map(evaluate_game,((s,plan["seed"],plan["roots"],plan["draws"]) for s in plan["test"])) for r in group]
    save(directory/"forecasts.json",records)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    save(directory/"receipt.json",dict(rows=len(records),pins=len(pins),forecast=sha(directory/"forecasts.json"),
                                       protocol=sha(directory/"protocol.json"),model=sha(directory/"model.json")))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("stage",choices=("register","run"))
    if ap.parse_args().stage=="register":
        register()
    else:
        with compute_slot("fit private defensive preferences and forecast next-turn tactical menus"):
            run(read(ROOT/f"benchmarks/plans/{ID}.json"))
