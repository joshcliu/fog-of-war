"""Play one saved private decision and two prefix turns without referee truth."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve.player import wire


def check(plan, binary, stockfish, python):
    fixture = json.loads((HERE/"fixture.json").read_bytes())
    checks = []
    for mode, bank in (("refine",180),("reply",180),("reply",18)):
        env = dict(os.environ, FOGITOS_EXACT_BELIEF="1", FOGITOS_EXTRA_MODE=mode, FOGITOS_EXTRA_MS="500",
                   FOW_TACTICAL32="tactical", FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
                   FOW_PRIOR_PYTHON=str(python), FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                   OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        # The wire contains absolute deadlines. Give the low-clock final turn
        # its own deadline only when the preceding two turns actually finish.
        with subprocess.Popen([binary,"candidate",fixture["side"],str(plan["probeSeed"]),stockfish,"0"],
                              env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                assert proc.stdout.readline().strip() == b"READY"
                for i,turn in enumerate(fixture["turns"],1):
                    b = 180 if turn["forced"] != "-" else bank
                    proc.stdin.write(wire(i,"-",turn["forced"],b,time.monotonic()+b-2,turn["views"]))
                    proc.stdin.flush()
                    row = json.loads(proc.stdout.readline())
                    assert row["combinedBelief"] and row["tacticalEnabled"] and row["choice"] != "-"
                    assert row["extraMs"] == 500 and row["extraMode"] == mode
                    if turn["forced"] != "-":
                        assert row["choice"] == turn["forced"] and row["extraSeconds"] == 0
                assert row["choice"] in row["strategy"]
                if bank < 20:
                    assert row["extraBudget"] == row["extraSeconds"] == row["extraPasses"] == 0
                else:
                    assert row["extraBudget"] == .5 and row["extraPasses"] > 0
                    if mode == "refine":
                        assert row["extraOpponentNodes"] == row["extraAnswerNodes"] == 0
                    else:
                        assert row["extraAnswerNodes"] > 0
                checks.append(dict(bank=bank,**{k:v for k,v in row.items() if k.startswith("extra") or k=="choice"}))
            finally:
                proc.stdin.close()
                proc.wait(timeout=10)
        assert proc.returncode == 0
    return checks
