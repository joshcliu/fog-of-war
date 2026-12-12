"""Measure whether two rollout repeats can teach a move preference on old data."""
from collections import Counter
import math
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def correlation(pairs):
    a,b=zip(*pairs)
    return statistics.correlation(a,b) if max(a)>min(a) and max(b)>min(b) else None


def main():
    plan_path = ROOT/"benchmarks/plans/sketch5-private-correction-returns-2026-11-14-v1.json"
    plan = read(plan_path)
    rows_path = ROOT/plan["output"]/"rows.json"
    records = read(rows_path)
    assert [row["job"] for row in records] == plan["jobs"] and len(records) == 672
    points = {}
    for row in records:
        job = row["job"]
        side = plan["cases"][str(job["parent"])]["side"]
        assert row["status"] == "complete" and row["result"] in ("1/2-1/2","1-0","0-1")
        points[job["opponent"],job["parent"],job["repeat"],job["action"]] = (
            .5 if row["result"] == "1/2-1/2" else float((row["result"]=="1-0") == (side=="white")))
    assert len(points) == 672
    by_opponent = {}
    for opponent in ("release","misty-resolve"):
        pairs, no_changes = [], 0
        signs = Counter()
        for case in plan["cases"].values():
            if len(set(case["actions"])) < 2:
                no_changes += 1
                continue
            gaps = [points[opponent,case["index"],i,1]-points[opponent,case["index"],i,0] for i in range(4)]
            first, last = statistics.mean(gaps[:2]), statistics.mean(gaps[2:])
            pairs.append((first,last))
            kind = "firstTied" if first==0 else "secondTied" if last==0 else (
                "same" if first*last>0 else "opposite")
            signs[kind] += 1
        rng = random.Random(20771114)
        bootstrap = [correlation(rng.choices(pairs,k=len(pairs))) for _ in range(5000)]
        draws = sorted(r for r in bootstrap if r is not None and math.isfinite(r))
        assert len(draws) >= 4950
        by_opponent[opponent] = dict(distinctActionParents=len(pairs),sameMoveControls=no_changes,
            correlation=correlation(pairs),parentBootstrap95=[draws[int(.025*len(draws))],draws[int(.975*len(draws))]],
            signCounts=signs,firstNonTies=sum(v for k,v in signs.items() if k!="firstTied"),
            bothNonTies=signs["same"]+signs["opposite"])
    result = dict(purpose="Exploratory split-half repeatability of an action-value label, conditional on a real archived position.",
                  limits="Each half uses two repeats on the same true board. Bootstrap resamples parent positions within opponent. The archive was previously analyzed. No model fit, fresh games, private-world sampling or strength claim.",
                  repetitions=[[0,1],[2,3]],byOpponent=by_opponent, codeSha=sha(Path(__file__)),inputSha=sha(rows_path),protocolSha=sha(plan_path))
    save(ROOT/"results/private-paired-return-repeatability-2026-11-14.json",result)
    print(by_opponent)


if __name__=="__main__":
    with compute_slot("frozen search action label repeatability"):
        main()
