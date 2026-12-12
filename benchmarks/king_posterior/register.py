"""Verify the learned module independently and preregister the playable checkpoint."""
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.king_posterior.build import ARCHIVE, FORECAST, NAME, RATES, compose
from benchmarks.king_posterior.verify import verify
from benchmarks.submission_composition.study import read,sha

ID = "sketch5-king-posterior-games-2026-11-17-rc1"


def register():
    old_path = Path("benchmarks/plans/sketch5-threat-reply-2026-11-16-rc1.json")
    old = read(old_path)
    result = verify()
    print("Independent historical replay:", result, flush=True)
    base = old["archives"]["release"]
    seeds = dict(safety=461117001,frozen=461117101,auxiliary=461117201)
    seeds["misty-opening"] = 461117301
    games = []
    for stage,arm,op in [("safety","posterior","frozen"), ("population","posterior","frozen"),
                         *(( "population",arm,op) for arm in ("posterior","release") for op in ("auxiliary","misty-opening"))]:
        first = seeds["safety" if stage=="safety" else op]
        for seed in range(first,first+(4 if stage=="safety" else 12)):
            for color in ("white","black"):
                games.append(dict(id=f"{arm}-{stage}-{op}-{seed}-{color}", stage=stage,arm=arm,
                                  opponent=op,seed=seed,color=color))
    assert len(games)==len({r["id"] for r in games})==128
    seeds_used = {r["seed"] for r in games}
    for path in Path("benchmarks/plans").glob("*.json"):
        text = path.read_text()
        if "461117" in text:
            previous = json.loads(text)
            if isinstance(previous,dict):
                assert not any(isinstance(g,dict) and g.get("seed") in seeds_used for g in previous.get("games",[])),path
    random.Random(461117501).shuffle(games)
    sources = ["benchmarks/conditional_king/policy.py","benchmarks/private_danger/king_filter.py",
               "benchmarks/private_danger/predict.py","benchmarks/conditional_king/design.json",
               old["rosterPlan"],str(old_path),RATES,*(str(p) for p in Path("benchmarks/king_posterior").glob("*.py"))]
    hashes = dict(old["hashes"])
    for path in sources:
        hashes[path] = sha(ROOT/path)
    remote = {p:sha(ROOT/p) for p in (base,FORECAST+"/model.json",FORECAST+"/sealed.json",FORECAST+"/review.json")}
    archive = ROOT/"dist"/ARCHIVE
    digest = compose(ROOT/base,archive)
    plan = {k:old[k] for k in ("resources","clocks","maxGameSeconds","wallSeconds","python","rosterPlan")}
    plan.update(id=ID,registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+ID,
                runner="benchmarks/king_posterior/study.py",wireSeed=461117601,
                archives={"release":base},labels={"posterior":NAME,"release":old["labels"]["release"]},
                intervention="Weight each represented enemy king location by its sealed private posterior in the existing counterfactual-reach passes. Within a location every previously equiprobable world gets the same multiplier. Preserve root draw, gadget multipliers, opening, clock, expansion and final king guard.",
                gate="All 8 short clocks and 120 normal games must complete with clean audits. In normal games require at least 4 candidate games with a nonuniform weighted pass, 15/24 head-to-head with v5, at least 12/24 against each historical opponent, and at least as many combined population points as v5 on identical seeds and colors. A pass qualifies fresh independent confirmation. Count all failures. No replacement games.",
                independentReplay=result,expectedArchive=digest,hashes=hashes,remoteHashes=remote,games=games)
    with (ROOT/"benchmarks/plans"/(ID+".json")).open("x") as f:
        json.dump(plan,f,indent=2)
        f.write("\n")
    print(ID,digest,len(games),flush=True)


if __name__=="__main__":
    with compute_slot("verify historical king forecasts, then freeze playing checkpoint"):
        register()
