"""Read saved Misty records; never run a bot, referee, or counterfactual.

Run from the repository root with standard-library Python. The interrupted turn
has no completed decision metric, so it is reported separately from averages.
"""
from __future__ import annotations

import hashlib
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "results/sketch5-misty-incumbent-2026-10-29"
DIAGNOSTIC = ROOT / "results/sketch5-misty-root-diagnostic-2026-10-29"
OUT = ROOT / "results/misty-followup-preparation-2026-10-29/timing-audit.json"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(values):
    ordered = sorted(values)
    return dict(count=len(values), mean=statistics.mean(values),
                median=statistics.median(values),
                p95=ordered[min(len(ordered) - 1, int(.95 * len(ordered)))],
                maximum=max(values))


def main():
    summary = read(STUDY / "screen-summary.json")
    decisions = [dict(m, seed=g["seed"], color=g["color"])
                 for g in summary["games"] for m in g["metrics"]]
    events = [e for m in decisions for e in m["upstreamTelemetry"]]
    updates = [e for e in events if e["kind"].startswith("observe_")]
    tail_game = STUDY / "matches/screen-97106-black/game/97106-black.json"
    tail_log = tail_game.with_name("97106-black-metrics.upstream.jsonl")
    failure = read(tail_game)
    last_event = json.loads(tail_log.read_text().splitlines()[-1])
    prior = next(m for m in decisions if
                 (m["seed"], m["color"], m["ply"]) == (97106, "black", 91))
    # Guard against silently interpreting another failure or a truncated fetch.
    assert summary["results"]["games"] == 11 and len(decisions) == 346
    assert failure["reason"] == "Time forfeit"
    assert failure["frames"][-1]["ply"] == 93
    assert last_event["kind"] == "observe_own_move"
    assert last_event["p_post"] == 4519493
    probe_rows = []
    for p in sorted(DIAGNOSTIC.glob("*/result.json")):
        d = read(p)
        probe_rows.append(dict(d, folder=p.parent.name))
    assert len(probe_rows) == 32
    root_costs = []
    for case in sorted({d["case"] for d in probe_rows}):
        for cap in (32, 256):
            rows = [d for d in probe_rows if d["case"] == case
                    and d["requestedRoots"] == cap
                    and "-workers1-" in d["folder"]]
            root_costs.append(dict(case=case, requestedRoots=cap,
                                  actualRoots=[d["actualRoots"] for d in rows],
                                  meanPickSeconds=statistics.mean(
                                      d["searchSeconds"] for d in rows),
                                  treeNodes=[d["treeNodes"] for d in rows]))
    report = dict(
        generatedAt=datetime.now(timezone.utc).isoformat(),
        method="Saved JSON analysis only; no bot execution or counterfactual play.",
        percentileMethod="Sorted values at floor(0.95*n); completed decisions only.",
        sourceHashes={str(p.relative_to(ROOT)): sha(p) for p in
                      (STUDY / "screen-summary.json", tail_game, tail_log,
                       DIAGNOSTIC / "comparison.json", DIAGNOSTIC / "progress.json")},
        partialScreen=summary["results"],
        completedDecisionSeconds=stats([m["decisionSeconds"] for m in decisions]),
        completedBeliefSeconds=stats([m["beliefSeconds"] for m in decisions]),
        completedBeliefAbove1s=sum(m["beliefSeconds"] > 1 for m in decisions),
        completedBeliefAbove5s=sum(m["beliefSeconds"] > 5 for m in decisions),
        completedDecisionAbove10s=sum(m["decisionSeconds"] > 10 for m in decisions),
        maxCompletedBelief=max(e["p_post"] for e in updates),
        completedDownsampleEvents=sum(bool(e["downsampled"]) for e in updates),
        interruptedTurn=dict(
            seed=97106, color="black", ply=93,
            inputClockSeconds=failure["frames"][-1]["clocks"][1],
            lastCompletedDecision=prior, lastCompletedPhase=last_event,
            missing="No opponent-update completion or search event before forfeit.",
            limitation="Interrupted turn is excluded from completed-decision averages."),
        largestBeliefUpdates=sorted(decisions, key=lambda d:d["beliefSeconds"], reverse=True)[:6],
        earlyLoss=dict(seed=97104, color="white", ply=6, move="c1e3",
                       beliefBoards=8, rootCap=32,
                       interpretation="No depletion; increasing the root cap cannot add worlds when only eight exist. Exact risk/guard replay remains untested."),
        rootDiagnostic=read(DIAGNOSTIC / "progress.json"),
        rootCostByCase=root_costs,
        diagnosticLimit="Fixed 128 iterations, fresh processes, historical private histories; not strength or timed-parallel approval.",
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"output": str(OUT), "completedDecisions": len(decisions),
                      "partialScore": summary["results"],
                      "diagnosticComplete": len(probe_rows)}, indent=2))


if __name__ == "__main__":
    main()
