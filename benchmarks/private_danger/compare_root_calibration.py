"""Separate tournament results from king-location accuracy and compare matched-sample diagnostics."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.private_danger import census_audit
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save

ID="sketch5-king-balanced-roots-2026-11-14-rc2"


def game(spec):
    census_audit.OUT=ROOT/"results"/ID
    return census_audit.analyze(spec)


def summarize(rows):
    c=sum((Counter(r["counts"]) for r in rows),Counter())
    small,broad=[],[]
    for r in rows:
        n=r["counts"]["hiddenCompared"]
        if n:
            small.append(r["errors"]["small"]/n)
            broad.append(r["errors"]["broad"]/n)
    return dict(games=len(rows),rootCoveredHiddenTurns=c["hiddenCompared"],searchMissed=c["smallMissing"],bothMissed=c["bothMissing"],
                broadMissed=c["broadMissing"],searchBrier=float(np.mean(small)),broadBrier=float(np.mean(broad)))


def main():
    base=ROOT/"results"/ID
    assert read(base/"gate.json")["completed"]
    control=read(ROOT/"results/private-king-census-rc1-audit.json")
    previous=[r for r in control["games"] if r["stage"]=="population"]
    specs=[g for g in read(base/"protocol.json")["games"] if g["stage"]=="population"]
    with ProcessPoolExecutor(8) as pool:
        evaluated=list(pool.map(game,specs))
    groups={op:summarize([r for s,r in zip(specs,evaluated,strict=True) if s["opponent"]==op])
            for op in sorted({s["opponent"] for s in specs})}
    save(ROOT/"results/private-balanced-roots-rc2-calibration.json",dict(candidate=groups,
         earlierControlOpeningMisty=summarize(previous),
         warning="Each within-cohort comparison uses the same live turns. Cross-cohort differences reflect different seeds and reached positions as well as the policy."))


if __name__=="__main__":
    with compute_slot("compare private king calibration on tournament traces"):
        main()
