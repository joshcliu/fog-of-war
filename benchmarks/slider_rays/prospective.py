"""Score the preregistered stress games with the locked model and calibration."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.slider_rays.evaluate import (DESIGN, TRAINED, OUT, MODES, Predictor, evaluate,
                                             load_games, read, save, sha, compute_slot)

STUDY = "sketch5-slider-rays-origins-2026-11-14-rc1"


def score():
    plan = read(ROOT/"benchmarks/plans"/(STUDY+".json"))
    base = ROOT/plan["output"]
    assert read(base/"protocol.json")==plan
    assert read(base/"gate.json")["completed"] and read(base/"gate.json")["releaseIntegrityPassed"]
    assert read(base/"inputs-before.json")==read(base/"inputs-after.json")
    assert read(base/"startup-audit.json")["initializations"]==104
    for file, digest in plan["hashes"].items():
        assert sha(ROOT/file)==digest,file
    training = read(TRAINED/"training.json")
    calibration = read(OUT/"calibration.json")
    for m in MODES:
        assert sha(TRAINED/(m+".npz"))==calibration["models"][m]==training["runs"][m]["weights"]
    models = {m:Predictor(TRAINED/(m+".npz"),m=="history") for m in MODES}
    games = load_games([STUDY],models,set())
    assert len(games)==48
    public = {r["trajectory"] for r in read(TRAINED/"partition.json")}
    previous = {r["trajectory"] for r in calibration["records"]}
    previous.update(r["trajectory"] for r in read(OUT/"historical-audit.json")["records"])
    common = [g for g in games if g["trajectory"] in previous|public]
    result = evaluate(games,calibration["coefficients"])
    intervals = result["pairedBrierGainIntervals"]
    result["advance"] = result["diagnosticPass"] and all(lo>0 for lo,_ in intervals.values())
    result["previouslySeenTrajectories"] = [g["id"] for g in common]
    repeats = {(g["op"],g["seed"]) for g in common}
    if repeats:
        unique = [g for g in games if (g["op"],g["seed"]) not in repeats]
        if unique:
            sensitivity = evaluate(unique,calibration["coefficients"])
            del sensitivity["records"]
            result["uniquePairSensitivity"] = sensitivity
    result.update(weights=calibration["models"], calibration=sha(OUT/"calibration.json"),
                  collection=sha(base/"gate.json"), plan=sha(ROOT/"benchmarks/plans"/(STUDY+".json")),
                  testCode=sha(Path(__file__)))
    save(OUT/"prospective.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("records","uniquePairSensitivity")},indent=2))


if __name__=="__main__":
    with compute_slot("frozen slider-ray prospective game audit"):
        score()
