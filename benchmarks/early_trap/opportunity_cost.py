"""Test whether agreement with the existing position evaluator prevents expensive attacks."""
from pathlib import Path
import json
import math
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

TRIAL = "sketch5-forcing-attack-returns-2026-11-15-v1"
DEST = "results/local-forcing-opportunity-cost-2026-11-15-v1"

def seal():
    plan_file = ROOT / "benchmarks/plans" / (TRIAL + ".json")
    out = ROOT / DEST
    out.mkdir(exist_ok=False)
    save(out / "design.json", dict(protocol=sha(plan_file),
        method="Exploratory follow-up specified before fetching or inspecting any arm scores. Keep a forcing proposal only when its archived private search value is at least the native move's value. Abstain if either value is missing or nonfinite. Evaluate only the same first proposal per game, with zero paired gain for an abstention and no later switch. Require at least eight accepted independent origin seeds and a positive lower 95 percent origin-bootstrap bound against each defender to support an independent trial. This secondary analysis does not change the main attack study's advancement rule."))
    private = []
    for c in read(plan_file)["cases"].values():
        trace = ROOT / c["folder"] / "opponent.jsonl"
        row = next(r for r in map(json.loads, trace.open()) if r["ply"] == c["ply"])
        assert row["move"] == c["actions"][0]
        values = [row["kingGuard"]["values"].get(a) for a in c["actions"]]
        accept = all(isinstance(v, (int, float)) and math.isfinite(v) for v in values) and values[1] >= values[0]
        private.append(dict(parent=c["index"], origin=c["originGame"], actions=c["actions"],
                            digest=row["digest"], values=values, accept=accept))
    save(out / "private.json", private)
    print("Accepted",sum(r["accept"] for r in private),"of",len(private))

def score():
    out = ROOT / DEST
    study = ROOT / "results" / TRIAL
    audited = read(study / "attack-return-audit.json")
    private = read(out / "private.json")
    assert len(private) == len(audited["cases"]) == 28
    results = {}
    for opponent in ("release", "misty-resolve"):
        differences = []
        native = total = excluded_delta = 0.
        for rule, case in zip(private, audited["cases"], strict=True):
            assert (rule["origin"], rule["actions"]) == (case["origin"], case["actions"])
            old, alternative = case["points"][opponent]
            chosen = alternative if rule["accept"] else old
            differences.append((chosen - old)/2.)
            native += old
            total += chosen
            if not rule["accept"]:
                excluded_delta += alternative-old
        rng = random.Random(121335930)
        draws = sorted(sum(rng.choices(differences,k=28))/28 for _ in range(5000))
        results[opponent] = dict(native=native, acceptedPolicy=total, denominator=56,
            rejectedAttackMinusNative=excluded_delta, gain=sum(differences)/28, paired95=[draws[124],draws[4874]])
    accepted = sum(r["accept"] for r in private)
    report = dict(accepted=accepted, results=results, exploratory=True,
                  supported=accepted>=8 and all(r["paired95"][0]>0 for r in results.values()))
    save(out / "result.json", report)
    print(report)

if __name__ == "__main__":
    with compute_slot("seal or evaluate the position-value agreement comparison"):
        {"seal":seal,"score":score}[sys.argv[1]]()
