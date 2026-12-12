"""Offline policy evaluation on independently adjudicated, matched Sketch5 continuations."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.branch_iteration.multifidelity_worlds import private_worlds
from benchmarks.branch_iteration.native_planner_agreement import paired_interval
from benchmarks.contextual_search.reply_views import kernel, OUT as FORECAST
from benchmarks.contextual_search.return_policy import OUT, describe, empirical, decide

PLAN = ROOT/"benchmarks/plans/contingent-return-policy-2026-11-16-v1.json"
PANELS = ROOT/"benchmarks/plans/local-native-planner-agreement-2026-11-16-v1.json"


def panels():
    settings = read(PANELS)
    for name in ("historical","fresh"):
        specs, plan = settings[name]
        yield name, read(ROOT/plan), {r["spec"]["id"]:r["spec"] for r in read(ROOT/specs)
                                      if r["status"]=="complete"}


def catalogue(plan):
    excluded = Counter()
    seeds, openings = set(), set()
    for _, panel, _ in panels():
        for case in panel["cases"].values():
            prefix = read(ROOT/panel["discovery"]/case["id"]/"prefix.json")
            openings.add(tuple(e["move"] for e in prefix[:8]))
            seeds.add(case["originSeed"])
    games = {"train":[], "test":[]}
    signatures = set()
    for split,names in (("test",[plan["forecastHoldout"]]),("train",plan["training"])):
        test_openings, test_seeds = set(), set()
        for name in names:
            root = ROOT/"results"/name
            for file in sorted(set(root.glob("*/*/game/candidate.jsonl")) | set(root.glob("*/game/candidate.jsonl"))):
                summary = read(file.parent/"summary.json")
                if summary["stage"]!="population":
                    excluded[split+"ShortClock"]+=1
                    continue
                game = read(file.parent/"replay.json")
                if game["timeControl"]!={"baseSeconds":180.,"incrementSeconds":2.}:
                    raise ValueError("unexpected clock in population")
                moves = tuple(f["move"] for f in game["frames"][1:])
                opening = moves[:8]
                if len(opening)<8 or opening in openings or summary["seed"] in seeds:
                    excluded[split+"ReservedOrShort"]+=1
                    continue
                if (moves,summary["color"]) in signatures:
                    excluded[split+"DuplicatedTrajectory"]+=1
                    continue
                signatures.add((moves,summary["color"]))
                games[split].append(dict(path=str(file.relative_to(ROOT)),side=summary["color"],
                    seed=summary["seed"], opening=list(opening),traceHash=sha(file),
                    replayHash=sha(file.parent/"replay.json"),failure=summary.get("failure")))
                test_openings.add(opening)
                test_seeds.add(summary["seed"])
        openings.update(test_openings)
        seeds.update(test_seeds)
    return games,dict(excluded)


def extract(game):
    trace = ROOT/game["path"]
    frames = read(trace.parent/"replay.json")["frames"]
    white = game["side"]=="white"
    rows, counts = [], Counter()
    with trace.open() as handle:
        for line in handle:
            r = json.loads(line)
            i = r["ply"]
            if i<8 or r["source"] not in ("search","search_checkpoint") or not r.get("roots"):
                counts["earlyOrWithoutSearch"]+=1
                continue
            assert (i%2==0)==white and frames[i+1]["move"]==r["move"]
            view = frames[i][game["side"]]
            xs,live = describe(empirical(r["roots"]),view,white,r["move"])
            if not xs:
                counts["noCompatibleRoot"]+=1
                continue
            rows.append(xs[r["move"]])
            counts["partialCompatibleMass"]+=int(live<1.-1e-8)
    return np.array(rows), counts


@lru_cache(maxsize=1)
def evaluator():
    return joblib.load(OUT/"posterior.joblib"),kernel()


def intervention(job):
    name, case, private, trace = job
    start = time.monotonic()
    boards, excluded = private_worlds(private,trace,case)
    white = case["side"]=="white"
    view = read(private)["observations"][-1]
    fen = boards[0].fen(en_passant="fen",promoted=True)
    # Independent cross-check of the native hazard on each registered intervention.
    single, _ = describe({fen:1.},view,white)
    for m in case["actions"]:
        b = FowBoard(fen)
        b.push(chess.Move.from_uci(m))
        assert bool(single[m][-27]) == b.is_attacked_by(not white,b.king(white))
        assert single[m][-25] == 64-observation(b,white).count("?")
    prior = empirical(b.fen(en_passant="fen",promoted=True) for b in boards)
    result = decide(case["id"],case["actions"],prior,view,white,*evaluator())
    return dict(panel=name,id=case["id"],index=case["index"],seed=case["originSeed"],
                native=case["policy"]["native"],worlds=len(prior),excluded=excluded,
                elapsed=time.monotonic()-start, **result)


def earned(plan, rows):
    returns = defaultdict(dict)
    for j in plan["jobs"]:
        c = plan["cases"][str(j["parent"])]
        record = read(ROOT/plan["output"]/f"branch-{j['index']:04d}"/"result.json")
        assert record["job"]==j and record["status"]=="complete"
        outcome = record["result"]
        assert outcome in ("1-0","0-1","1/2-1/2")
        pts = .5 if outcome=="1/2-1/2" else float((outcome=="1-0")==(c["side"]=="white"))
        cell=returns[c["index"],j["opponent"],c["actions"][j["action"]]]
        assert j["repeat"] not in cell
        cell[j["repeat"]] = pts
    scores={}
    for op in plan["opponents"]:
        def points(row,policy):
            cell = returns[row["index"],op,row[policy]]
            assert len(cell)==plan["repeats"]
            return sum(cell.values())
        totals = {p:sum(points(row,p) for row in rows) for p in ("native","direct","contingent")}
        deltas=[(r["seed"],(points(r,"contingent")-points(r,"native"))/plan["repeats"]) for r in rows]
        scores[op]=dict(points=totals,denominator=len(rows)*plan["repeats"],interval=paired_interval(deltas))
    return scores


def main():
    plan=read(PLAN)
    with compute_slot("train and evaluate observation-contingent game-return policies"):
        OUT.mkdir(exist_ok=False)
        src=Path(__file__).with_name("return_features.cpp")
        subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC",src,"-o",OUT/"features.so"],check=True)
        modelplan=read(ROOT/"benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json")
        files=[PLAN,Path(__file__),src,src.with_name("return_policy.py"),src.with_name("contingent.py"),
               src.with_name("reply_views.py"),ROOT/"native/belief.cpp",OUT/"features.so",FORECAST/"branch.so",
               ROOT/modelplan["lookup"],ROOT/modelplan["head"]]
        save(OUT/"provenance.json",{str(f.relative_to(ROOT)):sha(f) for f in files})
        games, excluded=catalogue(plan)
        save(OUT/"manifest.json",dict(games=games,excluded=excluded))
        print("Eligible games",{k:len(v) for k,v in games.items()},excluded,flush=True)
        sets={}
        with ProcessPoolExecutor(max_workers=6) as pool:
            for split, catalogue_rows in games.items():
                sets[split]=list(pool.map(extract,catalogue_rows,chunksize=4))
        def outcome(g):
            replay=read((ROOT/g["path"]).parent/"summary.json")
            result=replay["result"]
            assert result in ("1-0","0-1","1/2-1/2")
            v=.5 if result=="1/2-1/2" else float((result=="1-0")==(g["side"]=="white"))
            assert v==replay["score"]
            return v
        train=[(g,x,outcome(g)) for g,(x,_) in zip(games["train"],sets["train"],strict=True) if len(x)]
        x=np.concatenate([x for _,x,_ in train])
        labels=np.concatenate([np.full(len(row),y) for _,row,y in train])
        weights=np.concatenate([np.full(len(row),1./len(row)) for _,row,_ in train])
        held=[(g,x) for g,(x,_) in zip(games["test"],sets["test"],strict=True) if len(x)]
        held_x=np.concatenate([x for _,x in held])
        predictions={}
        for name,cols in (("visible",slice(None,-30)),("posterior",slice(None))):
            forest=ExtraTreesRegressor(n_estimators=100,min_samples_leaf=30,max_features=1.,
                                       random_state=224116001,n_jobs=6)
            forest.fit(x[:,cols],labels,sample_weight=weights)
            predictions[name]=forest.predict(held_x[:,cols])
            forest.n_jobs=1
            joblib.dump(forest,OUT/(name+".joblib"),compress=3)
        idx=np.cumsum([0]+[len(row) for _,row in held])
        np.savez_compressed(OUT/"forecast-predictions.npz",**predictions,offsets=idx)
        jobs=[]
        for name,panel,specs in panels():
            for c in panel["cases"].values():
                jobs.append((name,c,ROOT/panel["discovery"]/c["id"]/(c["side"]+"-private.json"),
                             ROOT/specs[c["id"]]["directory"]/"opponent.jsonl"))
        with ProcessPoolExecutor(max_workers=6) as pool:
            choices=list(pool.map(intervention,jobs))
        save(OUT/"choices.json",choices)
        save(OUT/"seal.json",{f:sha(OUT/f) for f in ("choices.json","forecast-predictions.npz","visible.joblib","posterior.joblib","manifest.json")})
        errors={name:[] for name in predictions}
        for i,(g,row) in enumerate(held):
            for name,pred in predictions.items():
                errors[name].append(float(np.mean((pred[idx[i]:idx[i+1]]-outcome(g))**2)))
        briers={name:float(np.mean(values)) for name,values in errors.items()}
        brier_ci=paired_interval([(g["seed"],v-p) for (g,_),v,p in zip(held,errors["visible"],errors["posterior"],strict=True)])
        panel_scores={}
        for name,panel,_ in panels():
            rows=[r for r in choices if r["panel"]==name]
            panel_scores[name]=dict(scores=earned(panel,rows),positions=len(rows),
               switches=sum(r["contingent"]!=r["native"] for r in rows),differentFromDirect=sum(r["contingent"]!=r["direct"] for r in rows),
               medianSeconds=float(np.median([r["elapsed"] for r in rows])))
        scores=list(panel_scores["fresh"]["scores"].values())
        passed=briers["posterior"]<briers["visible"] and all(s["points"]["contingent"]>s["points"]["native"] for s in scores) and sum(s["points"]["contingent"]-s["points"]["direct"] for s in scores)>0
        report=dict(trainGames=len(train),trainOpenings=len({tuple(g["opening"]) for g,_,_ in train}),trainDecisions=len(x),
                    heldGames=len(held),heldOpenings=len({tuple(g["opening"]) for g,_ in held}),heldDecisions=len(held_x),
                    brier=briers,forecastImprovementInterval=brier_ci,panels=panel_scores,advance=bool(passed),
                    featureExclusions={split:dict(sum((c for _,c in items),Counter())) for split,items in sets.items()},
                    gameFailures={split:sum(bool(g["failure"]) for g in rows) for split,rows in games.items()})
        save(OUT/"review.json",report)
        print(json.dumps(report),flush=True)


if __name__=="__main__":
    main()
