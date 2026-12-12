"""An additional prespecified comparison against the engine's preferred member of the attacking pair."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def run(plan_file):
    p=read(plan_file)
    assert p["selfSha256"]==sha(Path(__file__))
    folder=ROOT/p["branchFolder"]
    result=read(folder/"mixture-review.json")
    assert result["completed"]==result["branches"]
    report={}
    for opponent,arm in result["opponents"].items():
        cases=[]
        for row in arm["evidence"]:
            spec=p["choices"][row["game"]]
            assert spec["mix"]==row["mixture"] and spec["native"]==row["native"]
            gains={r:mean(x["delta"] for x in trials) for r,trials in row["components"].items()}
            gains[row["native"]]=0.
            mix=mean(gains[m] for m in spec["mix"])
            assert abs(mix-row["conservativeGain"])<1e-8
            cases.append(dict(game=row["game"],cohort=row["cohort"],higher=gains[spec["higher"]],
                              lower=gains[spec["lower"]],mix=mix,mixOverHigher=mix-gains[spec["higher"]]))
        strata=defaultdict(list)
        for row in cases:
            strata[row["cohort"]].append(row["mixOverHigher"])
        rng=random.Random(1206134101)
        draws=sorted(mean(x for group in strata.values() for x in rng.choices(group,k=len(group))) for _ in range(5000))
        report[opponent]=dict(higherOverNative=mean(r["higher"] for r in cases),
                              lowerOverNative=mean(r["lower"] for r in cases),mixedOverHigher=mean(r["mixOverHigher"] for r in cases),
                              paired95=[draws[124],draws[4874]],cases=cases)
    save(folder/"mixed-versus-ranked.json",report)
    print({key:{k:v for k,v in r.items() if k!="cases"} for key,r in report.items()})


if __name__=="__main__":
    with compute_slot("compare the mixed policy to its predeclared deterministic component"):
        run(Path(sys.argv[1]))
