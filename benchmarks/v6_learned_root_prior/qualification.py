"""Fixed-work, two-color checks against native v6 using only recorded private packets."""
import os
from pathlib import Path
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_streamed_search.study import packets


ROOT = Path(__file__).resolve().parents[2]


def environment(model, python, enabled):
    return dict(FOW_PLACEMENT_PRIOR=str(int(enabled)), FOW_PRIOR_MODEL=str(model),
                FOW_PRIOR_PYTHON=str(python), FOW_PRIOR_SCRIPT=str(Path(__file__).with_name("server.py").resolve()))


def compare(cases, binary, engine, model, python):
    summaries = []
    for case in cases:
        seed, inputs = packets(case)
        trials = []
        for enabled in (False, True):
            args = SimpleNamespace(brain=str(binary), engine=str(engine), seed=seed, rounds=24)
            env = environment(model, python, enabled)
            with patch.dict(os.environ, env | {"FOW_PRIOR_AUDIT":"1"}):
                worker = Worker(args, "candidate", case["side"][0])
            try:
                records = []
                for index, (previous, views, bank, legal) in enumerate(inputs, 1):
                    end = time.monotonic()+90
                    worker.send(wire(index, previous, "-", bank, end, views))
                    row = worker.read(end)
                    assert row and row["choice"] in legal and row["priorEnabled"] == enabled
                    assert not (row["priorTransport"] or row["priorInvalid"]), (case,index,row)
                    records.append({k:row[k] for k in (
                        "choice","strategy","positions","priorScored","priorTV","priorSeconds","priorExpired",
                        "knightC6Before","knightC6After","iterations","rootWorlds")})
                trials.append(records)
            finally:
                worker.close()
        turns = []
        for left, right in zip(*trials,strict=True):
            assert left["positions"] == right["positions"]
            xs,ys = left["strategy"],right["strategy"]
            policy_tv = .5 * sum(abs(xs.get(a,0)-ys.get(a,0)) for a in xs.keys()|ys.keys())
            turns.append(dict(control=left,prior=right,policyTV=policy_tv))
        summaries.append(dict(case=case,turns=turns))
    return summaries

