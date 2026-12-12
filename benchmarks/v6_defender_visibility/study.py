"""Fit and grade immediate-loss forecasts against the locked archive roster."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import numpy as np
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import save
from benchmarks.v6_sparring.response import fit, predict
from benchmarks.v6_defender_visibility.features import features, GEOMETRY, CURRENT, HISTORY


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract(spec, brain, engine):
    folder = ROOT / spec["folder"]
    for name, digest in spec["hashes"].items():
        assert sha(folder/name) == digest
    named = read(folder/"spec.json")
    side = "black" if named["color"] == "white" else "white"
    receipt = read(folder/"receipt.json")
    cmd = receipt["commands"][int(side == "black")]
    assert receipt["clock"] == [180, 2]
    for flag, value in (("--brain", brain), ("--engine", engine)):
        assert cmd[cmd.index(flag)+1].endswith("/" + value)
    assert cmd[cmd.index("--role")+1] == "candidate" and cmd[cmd.index("--rounds")+1] == "0"
    assert int(cmd[cmd.index("--seed")+1]) == named[side+"Seed"]
    assert sum("player.py" in arg for arg in cmd) == 1
    with gzip.open(folder/"replay.json.gz", "rt") as f:
        game = json.load(f)
    audit_frames(game, 800)
    frames = game["frames"]
    opening = " ".join(fr["move"] for fr in frames[1:9])
    assert opening == spec["opening"] and named["seed"] == spec["seed"]
    board = referee.FowBoard()
    history = []
    rows = []
    counts = Counter()
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        history.append(before[side])
        move = board.parse_uci(after["move"])
        if ply >= 8 and board.turn == (side == "white"):
            x, bad, legal = features(board, history[-7:], ply)
            failed = int(move in bad)
            terminal = after["ply"] == len(frames)-1 and game["reason"] == "King capturable"
            assert failed == terminal
            if x is not None:
                rows.append(dict(ply=ply, features=x, failed=failed, opening=opening, move=move.uci()))
            else:
                counts["forced" if bad else "zeroRisk"] += 1
                assert not bad or len(bad) == legal
        board.push(move)
    return dict(id=named["id"], cohort=spec["cohort"], split=spec["split"], opening=opening,
                seed=spec["seed"], rows=rows, others=dict(counts), forfeit=game.get("failedSide"))


def loss(p, y):
    p = np.clip(p, 1e-10, 1-1e-10)
    return float(-np.log(p if y else 1-p))


def grade(games, models):
    forecasts = []
    per_game = []
    strata = defaultdict(list)
    calibration = defaultdict(list)
    for game in games:
        terms = []
        for row in game["rows"]:
            y = row["failed"]
            probabilities = {k:predict(model, row["features"]) for k, model in models.items()}
            losses = {k:loss(p, y) for k, p in probabilities.items()}
            briers = {k:(p-y)**2 for k,p in probabilities.items()}
            terms.append((losses, briers))
            key = "direct" if row["features"]["check"] else "selfExposure"
            strata[key].append((y, losses["geometry"]-losses["full"]))
            p = probabilities["full"]
            bin_id = int(np.searchsorted([.01,.05,.20,.50], p, side="right"))
            calibration[bin_id].append((y, p))
            forecasts.append(dict(id=game["id"],cohort=game["cohort"],opening=game["opening"],
                ply=row["ply"],observed=y,probabilities=probabilities,kind=key,move=row["move"]))
        if terms:
            per_game.append({k:[np.mean([r[i][k] for r in terms]) for i in (0,1)] for k in models})
    if not per_game:
        raise ValueError("No eligible held-out positions")
    summary = {k:dict(zip(("logLoss","brier"),np.mean([g[k] for g in per_game],axis=0))) for k in models}
    rng = np.random.default_rng(226123)
    idx = rng.integers(len(per_game), size=(8000,len(per_game)))
    comparisons = {}
    for left,right in (("constant","full"),("geometry","full"),("geometry","sight"),("sight","full")):
        diff = np.asarray([g[left][0]-g[right][0] for g in per_game])
        comparisons[left+"Minus"+right.title()] = dict(gain=float(diff.mean()),
            relative=float(diff.mean()/summary[left]["logLoss"]),paired95=np.quantile(diff[idx].mean(axis=1),[.025,.975]).tolist())
    primary = comparisons["geometryMinusFull"]
    positives = sum(r["observed"] for r in forecasts)
    return dict(scoredGames=len(per_game),eligible=len(forecasts),positives=positives,models=summary,
        comparisons=comparisons, passed=bool(len(per_game)>=30 and positives>=15 and primary["relative"]>=.03 and primary["paired95"][0]>0),
        strata={k:dict(rows=len(v),positives=sum(x[0] for x in v),rowAverageLogGain=float(np.mean([x[1] for x in v]))) for k,v in strata.items()},
        calibration={k:dict(rows=len(v),observed=sum(x[0] for x in v),meanProbability=float(np.mean([x[1] for x in v]))) for k,v in calibration.items()}), forecasts


def run(plan_path):
    plan = read(plan_path)
    out = ROOT / plan["output"]
    for path, digest in (plan["hashes"] | plan["remoteHashes"]).items():
        assert sha(ROOT/path) == digest, path
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/"protocol.json")
    roster = plan["roster"]
    splits = {split:[g for g in roster if g["split"]==split] for split in ("train","test")}
    for key in ("folder","seed","opening"):
        assert {g[key] for g in splits["train"]}.isdisjoint(g[key] for g in splits["test"])
        assert len(splits["test"]) == len({g[key] for g in splits["test"]})
    workers = min(4, len(os.sched_getaffinity(0)))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        games = list(pool.map(partial(extract,brain=plan["brain"],engine=plan["engine"]),roster,chunksize=2))
    train = [r for g in games if g["split"]=="train" for r in g["rows"]]
    names = {"constant":(), "geometry":GEOMETRY,"sight":GEOMETRY+CURRENT,"full":GEOMETRY+CURRENT+HISTORY}
    models = {k:fit(train,cols) for k,cols in names.items()}
    save(out/"models.json",models)
    test = [g for g in games if g["split"]=="test"]
    result, forecasts = grade(test, models)
    with gzip.open(out/"test-forecasts.json.gz","xt") as f:
        json.dump(forecasts,f)
    result.update(trainGames=len(splits["train"]),testGames=len(test),trainExamples=len(train),
                  trainPositives=sum(r["failed"] for r in train),cpuWorkers=workers,affinity=sorted(os.sched_getaffinity(0)),
                  missingOrFailedSeats=[(g["id"],g["forfeit"]) for g in games if g["forfeit"]],
                  otherTestPositions=dict(sum((Counter(g["others"]) for g in test),Counter())),
                  archivedCohorts=plan["cohorts"])
    save(out/"result.json",result)
    print(json.dumps(result),flush=True)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    with compute_slot(path.stem):
        run(path)
