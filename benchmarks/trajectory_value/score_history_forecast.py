"""Compare the two prospectively sealed private behavior models at the same search width."""
from datetime import datetime
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def compare(plan, predictions, rows):
    cases = {c["id"]: c for c in plan["cases"].values()}
    assert set(cases) == set(predictions)
    matrix = {}
    for row in rows:
        case = cases[row["origin"]]
        forecast = predictions[row["origin"]]
        assert forecast["actions"] == case["actions"] and case["native"] == case["actions"][0]
        outcomes = dict(zip(case["actions"], (row["native"], row["other"]), strict=True))
        key = row["origin"], row["defender"], row["repeat"]
        assert key not in matrix
        matrix[key] = [row["native"], outcomes[forecast["context"]["move"]], outcomes[forecast["history"]["move"]]]
    assert len(matrix) == 8*len(cases)
    data = {op:np.array([[matrix[case, op, rep] for rep in range(4)] for case in sorted(cases)])
            for op in plan["opponents"]}
    by_defender = {op:dict(zip(("native","context","history"), [float(x) for x in v.sum(axis=(0,1))], strict=True),
                           outOf=len(cases)*4) for op,v in data.items()}
    mean = np.stack(list(data.values())).mean(axis=(0,2))
    rng = np.random.default_rng(251116033)
    draws = rng.integers(len(mean), size=(20000,len(mean)))
    effects = {}
    for i, label in ((0, "versusNative"), (1, "versusMatchedContext")):
        delta = mean[:,2]-mean[:,i]
        effects[label] = dict(gain=float(delta.mean()), paired95=np.quantile(delta[draws].mean(axis=1), [.025,.975]).tolist())
    passed = (all(s["history"] > s["native"] for s in by_defender.values()) and
              effects["versusNative"]["paired95"][0]>0 and effects["versusMatchedContext"]["gain"]>0)
    return dict(terminalGames=2*len(matrix), byDefender=by_defender, **effects, eligibleForLinux=bool(passed))


def main():
    protocol = read(Path(__file__).with_name("history_rollout_protocol.json"))
    parent = read(ROOT/protocol["parent"])
    plan = read(ROOT/parent["originsPlan"])
    out = ROOT/protocol["output"]
    returns = ROOT/plan["output"]
    assert read(returns/"independent-replay.json")["resultHash"] == sha(returns/"review.json")
    seal = read(out/"seal.json")
    assert sha(out/"choices.json") == seal["forecasts"] and seal["pins"][parent["originsPlan"]] == sha(ROOT/parent["originsPlan"])
    assert datetime.fromisoformat(seal["sealedAt"]) < datetime.fromisoformat(
        read(ROOT/"results/remote-jobs"/plan["id"]/"state.json")["completedAt"])
    forecast = {r["origin"]:r for r in read(out/"choices.json")}
    result = compare(plan, forecast, read(returns/"review.json")["pairedRows"])
    result.update(predictionSeal=sha(out/"seal.json"), finalMatches=sha(returns/"review.json"))
    path = out/"terminal-evaluation.json"
    if path.exists():
        assert read(path)==result
    else:
        save(path,result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("score frozen neural and equal-work contextual exchange policies"):
        main()
