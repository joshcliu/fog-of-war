"""Qualify neural fitting and native inference without consuming chess outcome labels."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_search_allocation import build_neural, neural_scorer, scorer
from benchmarks.v6_search_allocation.boundary_probe import digest, replay
from benchmarks.v6_search_allocation.private_features import encode


def software_fixture(n, seed):
    rng = np.random.default_rng(seed)
    origins = []
    for i in range(n):
        phase, uncertain = rng.integers(0, 2, size=2)
        bank = rng.uniform(60, 220)
        ordinary_is_best = bank < 100
        leader_helpful = bool(phase) != bool(uncertain)
        rows = {}
        for arm in scorer.ARMS:
            leader = arm == "leader"
            rows[arm] = dict(legalMoves=32, ownPreviousMoves=8+15*int(phase),
                             clockSeconds=bank, remainingLoopSeconds=1.,
                             policyEntropy=1.+1.8*int(uncertain), logTotalVisits=6.,
                             leaderMass=.5, challengerMass=.15, challengerValueGap=.02,
                             targetIsLeader=int(leader), targetMass=.5 if leader else .15,
                             targetValueVsMean=.08, targetValueVsBest=-.02,
                             targetVisitShare=.3 if leader else .1,
                             logTargetVisits=4., targetVisitVariance=.1)
        best = "native" if ordinary_is_best else ("leader" if leader_helpful else "challenger")
        # Deliberately assigned software targets. No hidden chess boards or game scores enter fitting.
        repeats = [dict(stream=i*2+j, **{a:float(a==best) for a in ("native", *scorer.ARMS)}) for j in range(2)]
        origins.append(dict(opening=f"fixture-{i}", features=rows, repeats=repeats))
    return origins


def run(plan_path):
    plan = json.loads(plan_path.read_text())
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path, out/"protocol.json")
    for key, value in plan["inputs"].items():
        assert digest(ROOT/key) == value, key
    torch.set_num_threads(1)
    origins = software_fixture(plan["fitFamilies"]+plan["testFamilies"], plan["seed"])
    training, held = origins[:plan["fitFamilies"]], origins[plan["fitFamilies"]:]
    reserved = {origin["opening"] for origin in held}
    for invalid in (training+held[:1], training+training[:1]):
        try:
            neural_scorer.training_rows(invalid, reserved)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted overlapping opening")
    model = neural_scorer.fit(training, reserved, seed=plan["seed"], device="cpu")
    ridge = scorer.fit(training, held_out_openings=reserved)
    neural_scorer.export(out/"fixture-model.txt", model, margin=0.)
    hit = {"neural":0, "linear":0}
    for origin in held:
        xs = [origin["features"][a] for a in scorer.ARMS]
        gains = dict(neural=neural_scorer.predict(model,xs), linear=[ridge[0]+scorer.vector(x)@ridge[1] for x in xs])
        for kind, values in gains.items():
            chosen = ("native",*scorer.ARMS)[np.argmax([0.,*values])]
            hit[kind] += int(origin["repeats"][0][chosen])
    assert hit["neural"] >= plan["minSoftwareChoices"]
    base = ROOT/plan["base"]
    build_neural.build(base,out)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",base/"brain.cpp","-o",out/"native"],check=True)
    records = []
    parity = 0
    keys = ("choice","positions","rootWorlds","carriedWorlds","strategy","iterations","expansions")
    for i, spec in enumerate(plan["cases"]):
        data = json.loads((ROOT / spec["input"]).read_text())
        private = {k:data[k] for k in ("ownMoves","privateWire")}
        args = SimpleNamespace(brain=out/"native",rounds=12,engine=ROOT/plan["engine"],seed=plan["seed"]+i)
        with patch.dict(os.environ, {"FOW_RESEARCH_ALLOCATION_AUDIT":"1"}):
            os.environ.pop("FOW_RESEARCH_ALLOCATION_MODEL",None)
            native = replay(args,spec["side"],private)
            args.brain = out/"brain"
            off = replay(args,spec["side"],private)
            for a,b in zip(native, off, strict=True):
                assert all(a[k]==b[k] for k in keys)
                parity += 1
            os.environ["FOW_RESEARCH_ALLOCATION_MODEL"] = str(out/"fixture-model.txt")
            for rounds in (12,0):
                args.rounds = rounds
                row = replay(args,spec["side"],private)[-1]
                xs = encode(dict(bank=float(private["privateWire"][-1]), privateOwnMoves=private["ownMoves"],
                                 features=dict(loopRemaining=row["remainingLoopAtFork"], actions=row["auditRows"])))
                expected = neural_scorer.predict(model,[x["features"] for x in xs])
                observed = row["predictedPointGains"]
                np.testing.assert_allclose(observed, expected, atol=1e-4, rtol=1e-5)
                arm = ("native",*scorer.ARMS)[np.argmax([0.,*expected])]
                assert arm == row["allocationMode"] and row["choice"] in row["strategy"]
                records.append(dict(case=spec["id"],rounds=rounds,allocation=arm,move=row["choice"],
                                    error=float(max(abs(expected-observed))),micros=1e6*row["selectorSeconds"],
                                    expansions=row["targetCompleted"]))
    summary = dict(passed=True, device="cpu",syntheticFamilies=len(held),syntheticCorrect=hit,
                   parameters=sum(p.numel() for p in model[0].parameters()),defaultOffDecisions=parity,
                   records=records,brainSha256=digest(out/"brain"),modelSha256=digest(out/"fixture-model.txt"),
                   torchVersion=str(torch.__version__),scope="Synthetic return targets; real private inputs for inference only.")
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary),flush=True)


if __name__ == "__main__":
    with compute_slot("v6 nonlinear resource allocation software contract"):
        run(Path(sys.argv[1]).resolve())
