"""Score choices sealed before seeing the fresh Sketch5 action outcomes."""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def score():
    protocol = read(Path(__file__).with_name("private_exchange_protocol.json"))
    plan = read(ROOT/protocol["originsPlan"])
    trial = ROOT/plan["output"]
    analysis = ROOT/protocol["output"]
    seal = read(analysis/"seal.json")
    assert read(trial/"independent-replay.json")["resultHash"] == sha(trial/"review.json")
    assert sha(analysis/"choices.json") == seal["predictions"]
    assert seal["pins"][protocol["originsPlan"]] == sha(ROOT/protocol["originsPlan"])
    assert datetime.fromisoformat(seal["sealedAt"]) < datetime.fromisoformat(
        read(ROOT/"results/remote-jobs"/plan["id"]/"state.json")["completedAt"])
    choices = {row["origin"]: row for row in read(analysis/"choices.json")}
    branches = read(trial/"review.json")["pairedRows"]
    cases = {c["id"]:c for c in plan["cases"].values()}
    assert set(choices)==set(cases) and len(branches)==8*len(cases)
    rows = defaultdict(list)
    used = set()
    for row in branches:
        key = row["origin"], row["defender"], row["repeat"]
        assert key not in used
        used.add(key)
        case, policy = cases[row["origin"]], choices[row["origin"]]
        assert policy["native"]==case["native"] and policy["menu"]==case["actions"]
        pick = policy["action"]
        assert pick in case["actions"]
        result = row["native"] if pick == case["native"] else row["other"]
        rows[row["defender"],case["id"]].append((row["native"],result))
    defenders = {}
    differences = []
    for op in plan["opponents"]:
        assert all(len(rows[op, key])==4 for key in sorted(cases))
        scores = np.array([rows[op,key] for key in sorted(cases)])
        diff = np.mean(scores[:,:,1]-scores[:,:,0],axis=1)
        native, forecast = scores.sum(axis=(0,1))
        defenders[op] = dict(native=native, forecast=forecast, outOf=int(scores.shape[0]*4), difference=float(diff.mean()))
        differences.append(diff)
    effect = np.mean(differences,axis=0)
    rng = np.random.default_rng(read(ROOT/plan["design"])["bootstrapSeed"])
    interval = np.quantile(effect[rng.integers(len(effect),size=(20000,len(effect)))].mean(axis=1),[.025,.975])
    passed = all(r["difference"]>0 for r in defenders.values()) and interval[0]>0 and seal["medianSeconds"]<.25
    summary = dict(seal=sha(analysis/"seal.json"), matchReview=sha(trial/"review.json"), games=len(plan["jobs"]),
                   origins=len(cases), soleChangedDecision=True, byDefender=defenders,
                   meanDifference=float(effect.mean()), pairedOpening95=interval.tolist(), eligibleForLinux=bool(passed))
    path = analysis/"terminal-evaluation.json"
    if path.exists():
        assert read(path)==summary
    else:
        save(path,summary)
    print(summary)


if __name__ == "__main__":
    with compute_slot("score sealed private forecasts on the independent completed games"):
        score()
