"""Test if a timing signal predicts an independently replayed search at the same opening."""
import json
from pathlib import Path
import sys

import numpy as np

from benchmarks.v6_search_allocation.world_revision import midranks


def forward(predictor, target, keys):
    y = np.array([target[k]["revision"] for k in keys])
    def selection(feature):
        x = np.array([predictor[k][feature] for k in keys])
        order = sorted(range(len(keys)), key=lambda i: (-x[i], keys[i]))
        top = order[:len(keys)//4]
        rank_x, rank_y = midranks(x), midranks(y)
        rho = None if min(rank_x.std(), rank_y.std()) == 0 else float(np.corrcoef(rank_x, rank_y)[0,1])
        return dict(mean=float(y[top].mean()), correlation=rho)
    return dict(overall=float(y.mean()), movement=selection("movement"), spread=selection("spread"))


def grade(plan):
    directory = Path(plan["study"])
    rows = [json.loads(f.read_text()) for f in sorted(directory.glob("pilot-*-*.json"))]
    expected = json.loads((directory / "protocol.json").read_text())["cases"]
    assert len(rows) == 2*len(expected) and (directory/"summary.json").exists()
    tables = [{r["id"]:r for r in rows if r["repeat"]==i and r["eligible"]} for i in range(2)]
    keys = sorted(tables[0].keys() & tables[1].keys())
    if len(keys) < 18:
        return dict(passed=False, openings=len(keys), reason="Fewer than 18 usable paired private positions")
    results = [forward(tables[i], tables[1-i], keys) for i in range(2)]
    same_pair = sum(all(tables[0][key][f] == tables[1][key][f] for f in ("leader","challenger")) for key in keys)
    passed = all(r["movement"]["correlation"] is not None and r["movement"]["correlation"]>0
                 and r["movement"]["mean"] >= max(r["spread"]["mean"],r["overall"])+.02 for r in results)
    return dict(passed=passed, openings=len(keys), identicalCandidatePairs=same_pair, folds=results)


if __name__ == "__main__":
    plan = json.loads(Path(sys.argv[1]).read_text())
    with Path(plan["output"]).open("x") as f:
        json.dump(grade(plan), f, indent=2)
        f.write("\n")
