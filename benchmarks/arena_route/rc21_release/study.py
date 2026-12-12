"""Qualify the Linux package, then run matched panels only after the independent fork gate."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from release import build, digest, edit

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent
ROOT = RUNS.parent
P = json.loads((HERE / "protocol.json").read_text())
OP = "v10-rc19"
STAGES = ("safety", "screen", "confirmation")
COLORS = ("white", "black")


def check_seed_reservations():
    audit_plan = RUNS / P["stockAudit"] / "protocol.json"
    owned = dict(zip(("candidateSafety", "scoreScreen", "scoreConfirmation"),
                     (P[stage][OP]["firstSeed"] for stage in STAGES)))
    blocks = []
    for stage in STAGES:
        spec = P[stage][OP]
        for offset in (0, P["opponentSeedOffset"]):
            start = spec["firstSeed"] + offset
            blocks.append((start, start + spec["pairs"]))
    blocks.sort()
    if any(right > next_left for (_, right), (next_left, _) in zip(blocks, blocks[1:])):
        raise ValueError("Overlap in RC21 player streams")

    def integers(value):
        if type(value) is int and value >= 10**9:
            yield value
        elif isinstance(value, dict):
            for item in value.values():
                yield from integers(item)
        elif isinstance(value, list):
            for item in value:
                yield from integers(item)

    plans = [*(ROOT / "src").rglob("plan*.json"), *RUNS.glob("*/protocol.json"), *RUNS.glob("*/plan.json")]
    observed = False
    for path in plans:
        if HERE in path.parents:
            continue
        plan = json.loads(path.read_text())
        if path == audit_plan:
            reservations = plan["reservedFollowupSeedBases"]
            for key, first in owned.items():
                if reservations.pop(key) != first:
                    raise ValueError(("Wrong seed reservation", key))
            observed = True
        width = max(500, int(plan.get("pairsPerArm", 0) or 0))
        for first in integers(plan):
            if any(first+d < b and a < first+d+width for d in (0, P["opponentSeedOffset"]) for a, b in blocks):
                raise ValueError(("Occupied seed range", path, first))
    if not observed:
        raise ValueError("Missing stock audit seed reservation")
    wanted = [str(seed) for a, b in blocks for seed in range(a, b)]
    pattern = r'"(?:candidateSeed|opponentSeed|seed)"\s*:\s*(?:' + "|".join(wanted) + r")\b"
    scan = subprocess.run(["rg", "--threads", "1", "--no-ignore", "-l", "-g", "*.row.json", "-g", "rows.jsonl",
                           "-g", "closed.jsonl", "-g", "verified.jsonl", pattern, str(RUNS)], capture_output=True)
    if scan.returncode != 1:
        raise ValueError(("Existing game or failed seed scan", scan.stdout[:1000], scan.stderr[:500]))


def independent_gate(host, qualified):
    path = RUNS / P["matchedWork"]
    host.write(HERE / "progress.json", dict(stage="qualified, awaiting independent fork decision", lanes=[]))
    while not (path / "decision.json").is_file():
        if (path / "error.json").is_file():
            raise ValueError(("Matched-work infrastructure error", (path / "error.json").read_text()))
        time.sleep(30)
    decision = json.loads((path / "decision.json").read_text())
    if (path / "error.json").exists():
        raise ValueError("Matched-work decision has an infrastructure error")
    if not isinstance(decision.get("passed"), bool):
        raise ValueError("Unrecognized diagnostic decision")
    if digest(path / "closed.jsonl") != decision["ledgerSHA256"] or decision["games"] != 64 or decision["families"] != 32:
        raise ValueError("Incomplete matched-work ledger or wrong fingerprint")
    if not decision["passed"]:
        host.write(HERE / "decision.json", dict(passed=False, stage="matched-work", package=qualified["sha256"],
                                                diagnostic=decision, strengthGames=0))
        host.write(HERE / "progress.json", dict(stage="complete", reason="matched-work gate failed", strengthGames=0))
        return False
    if not (decision["pointGainPerGame"] > 0 and decision["openingPaired95"][0] > 0
            and decision["coverageDelta"] > 0 and decision["forfeits"] == 0):
        raise ValueError("Positive diagnostic did not meet its terminal/coverage/integrity gates")
    manifest = path / "lab-build/build.json"
    if digest(manifest) != decision["buildSHA256"]:
        raise ValueError("Different native fork build manifest")
    installed = json.loads(manifest.read_text())
    if (installed["gate"] != P["auditDecisionSHA256"] or installed["installer"] != qualified["installerSHA256"]
            or installed["menus"] != P["menus"] or installed["updates"] != P["updates"]
            or installed["packages"][P["base"]]["nativeBeforeLab"] != qualified["nativeBeforeLab"]):
        raise ValueError("The production search does not match the independently tested mechanism")
    host.write(HERE / "admitted.json", dict(diagnostic=decision, sha256=digest(path / "decision.json"),
                                            buildSHA256=decision["buildSHA256"], archiveSHA256=qualified["sha256"]))
    return True


def work_summary(metrics, arm):
    counts = Counter()
    for raw in metrics.read_text().splitlines():
        turn = json.loads(raw)
        receipt = turn.get("rc21")
        counts["turns"] += 1
        source = turn["decisionSource"]
        counts["fallbackTurns"] += source not in ("search", "prefix")
        counts["decision-" + source] += 1
        if arm == "stock":
            if receipt is not None:
                raise ValueError("RC21 settings contaminated stock")
            continue
        if receipt is None:
            # Python can supply a legal emergency action without any native diagnostics.
            if turn.get("decisionSource") == "search" and "iterations" in turn:
                raise ValueError("Native search result is missing its RC21 receipt")
            continue
        if receipt["mode"] != "paired" or type(receipt["complete"]) is not bool or type(receipt["attempted"]) is not bool:
            raise ValueError(("Invalid production work receipt", receipt))
        counts["receipts"] += 1
        if receipt["attempted"]:
            counts["attempts"] += 1
            counts["published"] += receipt["published"]
            counts["updates"] += receipt["updates"]
            counts["workMicros"] += receipt["workMicros"]
            counts["addedNodes"] += receipt["nodesAfter"] - receipt["nodesBefore"]
            counts["addedEvaluations"] += receipt["evaluatorCallsAfter"] - receipt["evaluatorCallsBefore"]
        if receipt["complete"]:
            if not receipt["attempted"] or (receipt["published"], receipt["updates"]) != (P["menus"], P["updates"]):
                raise ValueError(("Partial work counted as complete", receipt))
            counts["complete"] += 1
        counts["reason-" + str(receipt["reason"])] += 1
    return dict(counts)


def field(host, legacy, qualified):
    from estimate import summarize
    pkgs = {"candidate": HERE/P["candidate"], "stock": ROOT/"release"/P["base"]}
    legacy.P = host.PLAN = P
    host.acquire = legacy.available
    original_launch = host.launch

    def launch(slot, mode, item, specs):
        host.PACKAGE = pkgs[item[1]]
        return original_launch(slot, mode, item, specs)

    def validate(mode, item, specs, lane):
        op, arm, pair, color = item
        legacy.BASE = pkgs[arm]
        row = legacy.validate(mode, item, specs, lane)
        if min(row["candidateClock"], row["opponentClock"]) <= 0:
            raise ValueError(("Nonpositive terminal clock", item))
        metrics = host.HERE / mode / op / "metrics" / f"{arm}-{pair:03}-{color}.candidate.jsonl"
        row["rc21Work"] = work_summary(metrics, arm)
        return row

    host.launch, host.validate = launch, validate
    host.seeds = lambda spec, pair, color: (spec["firstSeed"] + pair, spec["firstSeed"] + pair + P["opponentSeedOffset"])
    results = {}
    for stage in STAGES:
        specs = P[stage]
        home = HERE / stage
        host.HERE = legacy.HERE = home
        host.write(HERE / "progress.json", dict(stage=stage, ledger=f"{stage}/progress.json"))
        runner = home / "runners" / OP
        runner.mkdir(parents=True)
        text = (ROOT/"src/runner.py").read_text()
        if text.count("else 'v7'") != 2:
            raise ValueError("Unrecognized referee player label")
        (runner/"runner.py").write_text(text.replace("else 'v7'", "else "+repr(OP)))
        shutil.copy2(ROOT/"src/referee.py", runner/"referee.py")
        leases = []
        try:
            mode = "safety" if stage == "safety" else "field"
            rows = host.play(mode, specs, leases)
        finally:
            for _, gang in leases:
                for handle in gang:
                    handle.close()
        host.verify(pkgs["candidate"], qualified["sha256"])
        host.verify(pkgs["stock"], P["baseSHA256"])
        host.verify(ROOT/"release"/OP, P["opponentHashes"][OP])
        result = summarize(rows, specs[OP])
        for arm in P["arms"]:
            armrows = [r for r in rows if r["arm"] == arm]
            result["scores"][arm]["wdl"] = dict(Counter(str(r["points"]) for r in armrows))
            result["scores"][arm]["forfeits"] = 0
            result["scores"][arm]["minCandidateClock"] = min(r["candidateClock"] for r in armrows)
            result["scores"][arm]["minOpponentClock"] = min(r["opponentClock"] for r in armrows)
            result["scores"][arm]["workByColor"] = {color: dict(sum((Counter(r["rc21Work"]) for r in armrows
                                                                     if r["color"] == color), Counter()))
                                                    for color in COLORS}
        rate, ref = (result["scores"][key] for key in ("candidate", "stock"))
        if stage == "safety":
            passed = min(rate["workByColor"][c].get("complete", 0) for c in COLORS) > 0
        elif stage == "screen":
            passed = rate["points"] >= 110 and rate["points"] - ref["points"] >= 6
        else:
            passed = rate["points"] > 240 and rate["ci95"][0] > .50 and rate["points"] > ref["points"]
        result.update(passed=passed, ledgerSHA256=digest(home/mode/"verified.jsonl"))
        results[stage] = result
        host.write(home/"decision.json", result)
        if not passed:
            break
    host.write(HERE/"decision.json", dict(passed=passed and stage=="confirmation", stage=stage, stages=results,
                                          package=qualified["sha256"]))
    host.write(HERE/"progress.json", dict(stage="complete", lastStage=stage))


def main():
    with (HERE/"started.json").open("x") as dest:
        json.dump(dict(time=time.time(), pid=os.getpid()), dest)
    if HERE.name != P["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Wrong execution context")
    subprocess.run(["sha256sum", "--quiet", "-c", "sources.sha256"], cwd=HERE, check=True)
    for rel, sha in P["dependencySHA256"].items():
        if digest(ROOT / rel) != sha:
            raise ValueError(("Changed dependency", rel))
    sys.path.insert(0, str(RUNS/"rc12c-overnight-belief-20261201-v1"))
    sys.path.insert(0, str(RUNS/"rc17-private-reply-20261201-v2"))
    import overnight as legacy
    host = legacy.host
    host.HERE = legacy.HERE = HERE
    legacy.P = host.PLAN = P
    for rel, sha in host.HARNESS.items():
        if digest(ROOT/"src"/rel) != sha:
            raise ValueError(("Changed harness", rel))
    for name, sha in {P["base"]:P["baseSHA256"], **P["opponentHashes"]}.items():
        host.verify(ROOT/"release"/name, sha)
    audit = RUNS / P["stockAudit"]
    if digest(audit/"decision.json") != P["auditDecisionSHA256"] or digest(audit/"field/verified.jsonl") != P["auditLedgerSHA256"]:
        raise ValueError("Stock audit fingerprint mismatch")
    host.write(HERE/"progress.json", dict(stage="checking seed reservations"))
    check_seed_reservations()
    host.write(HERE/"progress.json", dict(stage="qualifying Linux RC21"))
    qualified = build(HERE, ROOT, P, host, legacy.available)
    if independent_gate(host, qualified):
        field(host, legacy, qualified)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        with (HERE/"error.json").open("x") as dest:
            json.dump(dict(error=repr(exc), time=time.time()), dest)
        raise

