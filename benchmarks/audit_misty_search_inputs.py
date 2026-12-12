"""Audit recorded search inputs without replaying a bot or importing an engine.

This supplements the completed factorial integrity audit. Matching public seeds
or private histories does not prove matching sampled roots, belief order, RNG,
blueprint state, or evaluator state. Missing evidence stays explicitly unknown.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARMS = ("B", "R", "S", "RS")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def comparison(base, variant):
    require(len(base) == len(variant), "Unequal decision counts")
    counts = Counter()
    first = {}

    def remember(name, b, v):
        first.setdefault(name, {
            "ply": b["ply"], "privateDigest": b["digest"],
            "parentWorlds": b["currentWorlds"],
            "variantWorlds": v["currentWorlds"],
            "parentComplete": b["enumerationComplete"],
            "variantComplete": v["enumerationComplete"],
            "parentCoverage": b["snapshot"]["coverage"],
            "variantCoverage": v["snapshot"]["coverage"],
            "parentSource": b["source"], "variantSource": v["source"],
        })

    for b, v in zip(base, variant):
        # These are pre-existing telemetry fields, not reconstructed beliefs.
        for key in ("ply", "endpoint", "digest", "inputClockSeconds", "budgetSeconds"):
            require(b[key] == v[key], f"Different {key} at ply {b['ply']}")
        counts["privatePromptsMatched"] += 1
        same_size = b["currentWorlds"] == v["currentWorlds"]
        counts["sameBeliefCount"] += same_size
        if not same_size:
            remember("beliefCountDifference", b, v)
        if b["source"] != v["source"]:
            counts["differentDecisionSources"] += 1
            remember("decisionSourceDifference", b, v)
        # An emergency's empty roots are not an empty sample from a search.
        # Controller-level checkpoint roots may refer to a previous call, so
        # conservatively exclude them. A normal returned bounded solve sets
        # last_root_fens even when its internal deadline retains a checkpoint.
        roots_observed = all(r["source"] == "search" and r["roots"]
                             for r in (b, v))
        if not roots_observed:
            counts["rootComparisonUnavailable"] += 1
            continue
        counts["rootComparisons"] += 1
        same_order = b["roots"] == v["roots"]
        same_multiset = Counter(b["roots"]) == Counter(v["roots"])
        counts["sameOrderedRootSamples"] += same_order
        counts["sameRootMultisets"] += same_multiset
        counts["rootOrderOnlyDifferences"] += same_multiset and not same_order
        if not same_order:
            remember("orderedRootDifference", b, v)
        if not same_multiset:
            remember("rootMultisetDifference", b, v)
        exact = all(r["enumerationComplete"]
                    and r["snapshot"]["coverage"] == "exact" for r in (b, v))
        if exact:
            counts["bothBeliefsReportedExact"] += 1
            counts["rootDifferencesWithEqualExactCounts"] += same_size and not same_multiset
            if same_size and not same_multiset:
                remember("rootDifferenceWithEqualExactCounts", b, v)
    return {"counts": dict(counts), "firstDifferences": first}


def audit(plan_path, integrity_path):
    inputs = {}

    def read(path, lines=False):
        path = path.resolve()
        data = path.read_bytes()
        inputs[str(path.relative_to(ROOT))] = sha(data)
        return ([json.loads(line) for line in data.splitlines()]
                if lines else json.loads(data))

    plan = read(plan_path)
    integrity = read(integrity_path)
    require(integrity.get("auditPassed") is True, "Missing passed evidence integrity audit")
    require(integrity.get("strengthEvidence") is False, "Expected diagnostic evidence")

    def verified_hash(rel):
        matches = [v for k, v in integrity["inputHashes"].items()
                   if k == rel or (Path(k).is_absolute() and k.endswith("/" + rel))]
        require(len(matches) == 1, f"Missing or ambiguous integrity input: {rel}")
        require(inputs[rel] == matches[0], f"Input changed since integrity audit: {rel}")

    verified_hash(str(plan_path.resolve().relative_to(ROOT)))
    require(plan.get("strengthEvidence") is False and plan.get("gamesAuthorized") is False,
            "This auditor only accepts diagnostic protocols")
    out = ROOT / plan["output"]
    require(read(out / "protocol.json") == plan, "Protocol copy differs")
    cases = []
    totals = {a: Counter() for a in ARMS[1:]}
    for i, entry in enumerate(plan["privateCases"]):
        case = read(ROOT / entry["case"])
        require(inputs[entry["case"]] == plan["expectedFilesSha256"][entry["case"]],
                "Private case differs from registered input")
        prompts = [(ply, event["clock"]) for ply, event in enumerate(case["events"])
                   if "clock" in event]
        require(len(prompts) == entry["decisions"], "Unexpected private prompt count")
        by_arm = {}
        for arm in ARMS:
            path = out / "reports" / f"private-{i}-{arm}" / "decisions.jsonl"
            rows = read(path, lines=True)
            rel = str(path.relative_to(ROOT))
            verified_hash(rel)
            require(len(rows) == len(prompts), f"Incomplete history: {rel}")
            for row, (ply, clock) in zip(rows, prompts):
                require(row["ply"] == row["endpoint"] == row["snapshot"]["endpoint"] == ply,
                        f"Stale private endpoint: {rel}")
                require(row["digest"] == row["snapshot"]["digest"], "Digest mismatch")
                require(row["inputClockSeconds"] == clock, "Different private clock")
                require(isinstance(row["roots"], list), "Missing root telemetry")
                require(row["currentWorlds"] == row["snapshot"]["size"], "Size mismatch")
            by_arm[arm] = rows
        comparisons = {a: comparison(by_arm["B"], by_arm[a]) for a in ARMS[1:]}
        for arm, result in comparisons.items():
            totals[arm].update(result["counts"])
        cases.append({"case": entry["case"], "comparisons": comparisons})
    return {
        "auditPassed": True, "createdAt": datetime.now(timezone.utc).isoformat(),
        "auditorSha256": sha(Path(__file__).read_bytes()), "inputHashes": inputs,
        "cases": cases, "totals": {a: dict(v) for a, v in totals.items()},
        "matchedSearchInputsProven": False, "strengthEvidence": False,
        "gamesAuthorized": False, "originalDiagnosticPassed": integrity["passed"],
        "limitations": [
            "Matching recorded histories and seeds does not establish identical search inputs.",
            "Equal exact-belief counts do not prove equal ordered native world arrays.",
            "RNG, blueprint and evaluator state were not captured at solve entry; their equality is unknown.",
            "Internal bounded-solve interruption can preserve current roots; controller checkpoint and emergency rows are excluded from root comparison.",
            "Different sampled roots confound search-only attribution; this does not undo a failed integration gate.",
            "These teacher-forced histories are development evidence, never confirmation games or a strength score.",
        ],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--integrity-audit", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    require(not args.report.exists(), "Refuse to overwrite an evidence report")
    result = audit(args.plan.resolve(), args.integrity_audit.resolve())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({k: result[k] for k in ("auditPassed", "totals", "matchedSearchInputsProven",
                                           "originalDiagnosticPassed")}, indent=2))


if __name__ == "__main__":
    main()
