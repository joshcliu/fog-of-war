"""Measure action values for an identical private history across distinct enemy histories."""
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import argparse
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.plan_returns import native_ensemble_returns
from benchmarks.submission_composition.study import read


def best_on_other_repeat(values, held):
    best = np.flatnonzero(values == values.max())
    return float(np.mean(held[best]))


def compare(points):
    # Axes: seed repeat, hidden history and first action.
    assert points.shape == (2, 2, 2)
    blind = teacher = 0.
    for test in range(2):
        train = points[1-test]
        blind += best_on_other_repeat(train.sum(axis=0), points[test].sum(axis=0))
        for h in range(2):
            teacher += best_on_other_repeat(train[h], points[test,h])
    return dict(common=blind, privileged=teacher, native=float(points[:,:,0].sum()), rival=float(points[:,:,1].sum()))


def audit(plan, root):
    perfect = np.array([[[1.,0.],[0.,1.]]]*2)
    assert compare(perfect) == dict(common=2.,privileged=4.,native=2.,rival=2.)
    assert compare(np.ones((2,2,2)))["common"] == 4.
    matrix, pair_receipts, actor_receipts = {}, {}, {}
    counts, families = Counter(), {}
    for j in plan["jobs"]:
        c = plan["cases"][str(j["parent"])]
        r = read(root / f"branch-{j['index']:04d}" / "result.json")
        assert r["job"] == j and r["status"] == "complete"
        counts.update(wire_check(plan,root,j))
        k = (c["family"], j["opponent"], j["repeat"])
        assert actor_receipts.setdefault(k, r["receipt"][c["side"]]) == r["receipt"][c["side"]]
        assert pair_receipts.setdefault((*k,c["variant"]), r["receipt"]) == r["receipt"]
        cell = (*k, c["variant"], j["action"])
        assert cell not in matrix
        matrix[cell] = {"1-0":float(c["side"]=="white"), "0-1":float(c["side"]=="black"), "1/2-1/2":.5}[r["result"]]
        families.setdefault(c["family"],{})[c["variant"]] = c
    assert len(matrix) == 16*len(families) and len(pair_receipts) == len(matrix)//2
    by_family, totals, gains = {}, {}, []
    for family in sorted(families):
        c0, c1 = (families[family][v] for v in (0,1))
        assert c0["actions"] == c1["actions"] and c0["rootSeconds"] == c1["rootSeconds"]
        assert c0["actions"][0] == c0["native"] and c0["opening"] == c1["opening"]
        results = {}
        for opponent in plan["opponents"]:
            other = "black" if c0["side"] == "white" else "white"
            for repeat in (0,1):
                assert pair_receipts[family,opponent,repeat,0][other]["history"] != pair_receipts[family,opponent,repeat,1][other]["history"]
            points = np.array([[[matrix[family,opponent,r,h,a] for a in range(2)] for h in range(2)] for r in range(2)])
            s = compare(points)
            totals.setdefault(opponent, Counter()).update(s)
            results[opponent] = {**s,"outcomes":points.tolist()}
        by_family[family] = results
        gains.append(np.mean([(r["privileged"]-r["common"])/4. for r in results.values()]))
    rng = np.random.default_rng(plan["seedBase"] + 19)
    interval = np.quantile(np.array(gains)[rng.integers(len(gains),size=(20000,len(gains)))].mean(axis=1), [.025,.975])
    return dict(completed=len(matrix), cleanPlayerExits=2*len(matrix), plies=sum(counts.values()),
                families=len(families), points=totals, outOf=4*len(families), byFamily=by_family,
                rateDifference=float(np.mean(gains)), paired95=interval.tolist(),
                measurableInformationValue=bool(interval[0]>0 and all(s["privileged"]>s["common"] for s in totals.values())))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--plan", required=True, type=Path)
    path = p.parse_args().plan.resolve()
    with patch.object(native_ensemble_returns, "audit", audit):
        native_ensemble_returns.run(read(path), path)
