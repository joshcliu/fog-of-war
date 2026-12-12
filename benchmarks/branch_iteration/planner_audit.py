"""Rebuild every sealed choice using independent float64 inference and fresh Stockfish processes."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import json
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.planner_study import run_case,review
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.public_prior.inference import Prior
from benchmarks.submission_composition.study import read,save
from research.observation_planner import Reply,fit,evaluate


def replay_case(spec,plan):
    def independent(self,features):
        if not hasattr(self,"reference_weights"):
            self.reference_weights={k:v.astype(np.float64) for k,v in self.weights.items()}
        return dict(zip(features["legal"],reference(features,self.reference_weights),strict=True))
    with patch.object(Prior,"__call__",independent):
        return run_case(spec,plan)


def main():
    path=ROOT/"benchmarks/plans/local-observation-planner-2026-11-15-v1.json"
    p=read(path);source=ROOT/p["output"]
    p["output"]="results/local-observation-planner-audit-2026-11-15-v1"
    folder=ROOT/p["output"]
    with compute_slot("independent whole contingent planner"):
        folder.mkdir(exist_ok=False)
        shared=(("x","y"),("x","y")); distinct=(("x","y"),("x","z"))
        def toy(views):
            # In each world a different follow-up wins but a safe alternative always scores 0.2.
            rows=[{"probe":Reply(None,view,vals,"a"),"safe":Reply(.2,(),{},None)}
                  for view,vals in zip(views,({"a":1.,"b":-1.},{"a":-1.,"b":1.}),strict=True)]
            return fit(rows)[0]
        assert toy(shared)=="safe" and toy(distinct)=="probe"
        assert evaluate("a",{},[Reply(None,("unknown",),{"a":-.3,"b":.9},"a")])["value"]==-.3
        with ProcessPoolExecutor(max_workers=4) as pool:
            rows=list(pool.map(partial(replay_case,plan=p),p["cases"]))
        old=read(source/"cases.json")
        max_error=0.;policies=0;cases=0
        for a,b in zip(old,rows,strict=True):
            assert (a["spec"],a["status"])==(b["spec"],b["status"])
            if a["status"]!="complete":continue
            cases+=1
            ca=read(source/a["spec"]["id"]/"private-plan.json");cb=read(folder/b["spec"]["id"]/"private-plan.json")
            assert ca==cb and a["exposed"]==b["exposed"]
            policies+=sum(len(v) for v in cb["continuations"].values())
            for f in ("actual","validated"):
                for arm in a[f]:
                    max_error=max(max_error,abs(a[f][arm]["value"]-b[f][arm]["value"]))
        assert max_error<1e-6 and read(source/"result.json")==review(rows)
        result=dict(cases=cases,matchingContinuationEntries=policies,maximumValueDifference=max_error,
                    privateInputFixture=True,unknownObservationFixture=True,earnedTerminalTest=review(rows)["qualifiedForTerminalGames"])
        save(folder/"audit.json",result)
        print(json.dumps(result))


if __name__=="__main__":main()
