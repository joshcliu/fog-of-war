"""Audit the two disjoint executions and bound all scores for their missing return."""
from collections import Counter
from pathlib import Path
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.full_belief.grade_twin_ranker import score
from benchmarks.full_belief.twin_ranker import DESIGN
from benchmarks.submission_composition.study import read, save, sha

SUPPLEMENT = ROOT/"benchmarks/plans/sketch5-twin-unstarted-2026-11-18-v1.json"


def review():
    plan = read(SUPPLEMENT)
    parent_path = ROOT/plan["parentProtocol"]
    parent = read(parent_path)
    assert parent["jobs"] == plan["jobs"] and parent["cases"] == plan["cases"]
    directory = ROOT/read(DESIGN)["output"]
    frozen = read(directory/"seal.json")
    choices = read(directory/"sealed-choices.json")
    assert sha(directory/"sealed-choices.json") == frozen["choices"] and sha(directory/"model.json") == frozen["model"]
    for file, checksum in read(directory/"training-pins.json").items():
        assert sha(ROOT/file) == checksum
    original = read(ROOT/plan["stopAudit"])
    assert original["failed"] == [66] and original["unstarted"] == plan["unstarted"]
    supplement = ROOT/plan["output"]
    if not (supplement/"review.json").exists():
        print("Supplemental terminal success receipt unavailable. No scores opened.")
        return
    assert not (supplement/"failure.json").exists()
    methods = ("fitted", "native", "search", "reply")
    opponents = plan["opponents"]
    families = {str(row["family"]): {op: {"outcomes": np.full((2,2,2), np.nan)} for op in opponents}
                for row in choices}
    counts = Counter()
    turn_errors, segments, pair_receipts, focal_receipts = [], [], {}, {}
    for p, expected, failed in ((parent, original["completed"], [66]), (plan, plan["unstarted"], [])):
        root = ROOT/p["output"]
        assert read(root/"protocol.json") == p
        pins = read(root/"pins.json")
        for file, checksum in {**p["hashes"], **p["remoteHashes"]}.items():
            assert pins[file] == checksum
            if (ROOT/file).is_file():
                assert sha(ROOT/file) == checksum, file
        log = [json.loads(s) for s in (root/"progress.jsonl").read_text().splitlines()]
        assert sorted(r["index"] for r in log if r["ok"]) == sorted(expected)
        assert sorted(r["index"] for r in log if not r["ok"]) == failed
        assert {int(f.name.split("-")[1]) for f in root.glob("branch-*")} == set(expected+failed)
        audited = Counter()
        for index in expected:
            job = p["jobs"][index]
            assert job["index"] == index
            case = p["cases"][str(job["parent"])]
            branch = root/f"branch-{index:04d}"
            result = read(branch/"result.json")
            audited.update(wire_check(p, root, job))
            receipt = result["receipt"]
            family, op, repeat, variant = case["family"], job["opponent"], job["repeat"], case["variant"]
            key = (family, op, repeat)
            assert focal_receipts.setdefault(key, receipt[case["side"]]) == receipt[case["side"]]
            assert pair_receipts.setdefault((*key,variant), receipt) == receipt
            matrix = families[str(family)][op]["outcomes"]
            cell = (repeat, variant, job["action"])
            assert np.isnan(matrix[cell])
            matrix[cell] = {"1-0":float(case["side"]=="white"), "0-1":float(case["side"]=="black"),
                            "1/2-1/2":.5}[result["result"]]
            for side in ("white", "black"):
                for direction, packet in packets(branch/side):
                    if direction == "output" and (packet.get("row") or {}).get("error"):
                        turn_errors.append(dict(segment=p["id"], branch=index, side=side, ply=packet["ply"],
                                                error=packet["row"]["error"]))
        if not failed:
            receipt = read(root/"review.json")
            assert receipt["decisions"] == dict(audited) and receipt["completed"] == len(expected)
        counts.update(audited)
        segments.append(dict(study=p["id"], completed=len(expected), failed=failed, plies=sum(audited.values()),
                             progress=sha(root/"progress.jsonl"), pins=sha(root/"pins.json")))
    for c in choices:
        family = c["family"]
        first, second = (plan["cases"][str(2*family+i)] for i in range(2))
        assert c["actions"] == first["actions"] == second["actions"] and first["native"] == c["actions"][0]
        assert first["rootSeconds"] == second["rootSeconds"] and first["opening"] == second["opening"]
        other = "black" if first["side"] == "white" else "white"
        for op in opponents:
            for repeat in range(2):
                a, b = (pair_receipts[family,op,repeat,v][other] for v in range(2))
                assert a["history"] != b["history"]
    missing, = original["failed"]
    job = plan["jobs"][missing]
    c = plan["cases"][str(job["parent"])]
    row, = (x for x in choices if x["family"] == c["family"])
    assert all(row[k] == job["action"] for k in methods)
    matrix = families[str(c["family"])][job["opponent"]]["outcomes"]
    cell = (job["repeat"], c["variant"], job["action"])
    assert np.isnan(matrix[cell]) and sum(np.isnan(x["outcomes"]).sum()
        for family in families.values() for x in family.values()) == 1
    bounds = []
    for assumed in (0., 1.):
        matrix[cell] = assumed
        bounds.append(score(families, choices, opponents))
    assert bounds[0]["comparison"] == bounds[1]["comparison"]
    result = dict(eligibleForPlayingPrototype=False, segments=segments, auditedExits=2*511, decisions=counts,
                  turnErrors=turn_errors, missingIndex=missing, assumptions=[0,1],
                  missingDefender=job["opponent"], pointsRange=[b["points"] for b in bounds],
                  outOfPerOpponent=4*len(choices), comparison=bounds[0]["comparison"],
                  passedPointCriteriaOnly=bounds[0]["passedReturnGate"], seal=frozen["choices"],
                  grader=sha(Path(__file__)), protocols=[sha(parent_path),sha(SUPPLEMENT)])
    save(directory/"segmented-terminal-audit.json", result)
    print(json.dumps({k:result[k] for k in ("segments","comparison","pointsRange","eligibleForPlayingPrototype")}))


if __name__ == "__main__":
    with compute_slot("independent paired two-segment terminal audit"):
        review()
