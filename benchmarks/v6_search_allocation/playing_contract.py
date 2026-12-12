"""Exercise allocation fitting, exported inference, real-time clocks and default-off parity."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_search_allocation import build_playing, scorer
from benchmarks.v6_search_allocation.boundary_probe import digest, replay
from benchmarks.v6_search_allocation.private_features import encode


def fixture_model():
    # A planted treatment effect for software testing. No chess outcomes enter fit.
    rng = np.random.default_rng(71701)
    origins = []
    for i in range(128):
        context = float(rng.integers(2))
        rows = {}
        for arm in scorer.ARMS:
            x = {name:0. for name in scorer.FEATURES}
            x["targetIsLeader"] = float(arm=="leader")
            x["targetMass"] = context if arm=="leader" else 1-context
            rows[arm] = x
        targets = {a:rows[a]["targetMass"] for a in scorer.ARMS}
        origins.append(dict(opening=str(i), features=rows,
                            repeats=[dict(stream=i, native=.5, **targets)]))
    held = {o["opening"] for o in origins[96:]}
    model = scorer.fit(origins[:96], held_out_openings=held)
    try:
        scorer.fit(origins, held_out_openings=held)
    except ValueError as e:
        assert "held-out" in str(e)
    else:
        raise AssertionError("Accepted validation leakage")
    for o in origins[96:]:
        chosen = max(scorer.ARMS,key=lambda a:model[0]+scorer.vector(o["features"][a])@model[1])
        assert o["repeats"][0][chosen]==1
    return model


def contract(p, path):
    for name, expected in p["inputs"].items():
        assert digest(ROOT/name)==expected, name
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    base = ROOT/p["base"]
    subprocess.run(["c++","-O3","-std=c++17","-pthread",base/"brain.cpp","-o",out/"native"],check=True)
    build_playing.build(base,out)
    direction = np.zeros(len(scorer.FEATURES))
    direction[scorer.FEATURES.index("targetIsLeader")] = 1.
    models = dict(shadow=(0., direction*0), leader=(0., direction),
                  challenger=(1., -direction), projection=(.005, np.arange(16)*.0001),
                  planted=fixture_model())
    for name, model in models.items():
        scorer.export(out/(name+".txt"),model,margin=0.)
    records=[]
    keys=("choice","positions","rootWorlds","carriedWorlds","strategy","iterations","expansions")
    parity=0
    for i,c in enumerate(p["cases"]):
        # The archived files have additional research outputs. Select only the
        # two actor-supplied fields needed to reconstruct the observation prefix.
        data=json.loads((ROOT/c["input"]).read_text())
        private={k:data[k] for k in ("ownMoves","privateWire")}
        for rounds in (12,0):
            if not rounds and i not in p["timedCases"]:
                continue
            args=SimpleNamespace(brain=out/"native",rounds=rounds,engine=ROOT/p["engine"],seed=p["seed"]+i)
            if rounds:
                with patch.dict(os.environ,{"FOW_RESEARCH_ALLOCATION_AUDIT":"1"}):
                    os.environ.pop("FOW_RESEARCH_ALLOCATION_MODEL",None)
                    original=replay(args,c["side"],private)
                    args.brain=out/"brain"
                    off=replay(args,c["side"],private)
                for a,b in zip(original,off,strict=True):
                    assert all(a[k]==b[k] for k in keys) and "allocationMode" not in b
                    parity+=1
            args.brain=out/"brain"
            for name,model in models.items():
                if not rounds and name not in ("shadow","leader","challenger"):continue
                with patch.dict(os.environ,{"FOW_RESEARCH_ALLOCATION_MODEL":str(out/(name+".txt")),
                                            "FOW_RESEARCH_ALLOCATION_AUDIT":"1"}):
                    rows=replay(args,c["side"],private)
                assert all("allocationMode" not in r for r in rows[:-1])
                row=rows[-1]
                bank=float(private["privateWire"][-1])
                boundary=dict(privateOwnMoves=private["ownMoves"],bank=bank,
                              features=dict(actions=row["auditRows"],loopRemaining=row["remainingLoopAtFork"]))
                enc=encode(boundary)
                expected=[float(model[0]+scorer.vector(x["features"])@model[1]) for x in enc]
                observed=row["predictedPointGains"]
                assert np.allclose(observed,expected,atol=1e-7,rtol=1e-7),(observed,expected)
                best=int(expected[1]>expected[0])
                target=enc[best]["allocation"] if expected[best]>0 else "native"
                assert row["allocationMode"]==target and row["choice"] in row["strategy"]
                if target!="native":assert row["targetMove"]==enc[best]["targetMove"]
                records.append(dict(case=c["id"],fixedRounds=rounds,fixture=name,mode=target,
                            finalMove=row["choice"],targetMove=row["targetMove"],tried=row["targetAttempts"],
                            expanded=row["targetCompleted"],scoringMicros=1e6*row["selectorSeconds"],
                            searchSeconds=row["searchSeconds"],predictions=observed))
    timed=[r for r in records if not r["fixedRounds"]]
    assert all(any(r["mode"]==a and r["expanded"]>0 for r in timed) for a in scorer.ARMS)
    assert all(r["expanded"]==0 for r in records if r["mode"]=="native")
    report=dict(passed=True,defaultOffTurns=parity,scoredDecisions=len(records),timedDecisions=len(timed),
                syntheticHoldout=32,records=records,binarySha256=digest(out/"brain"),nativeSha256=digest(out/"native"),
                interpretation="Engineering fixtures and deliberately synthetic fit only")
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print({k:v for k,v in report.items() if k!="records"},flush=True)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    with compute_slot("v6 playing allocator scorer contract"):
        contract(plan,path)
