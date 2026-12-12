"""Run the preregistered matched comparisons using the frozen arena harness."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from release import digest, qualify

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent
ROOT = RUNS.parent
PLAN = json.loads((HERE / "protocol.json").read_text())


def main():
    with (HERE / "started.json").open("x") as receipt:
        json.dump({"pid": os.getpid(), "time": time.time()}, receipt)
    if HERE.name != PLAN["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Unexpected study context")
    subprocess.run(["sha256sum", "--quiet", "-c", "sources.sha256"], cwd=HERE, check=True)
    for rel, expected in PLAN["dependencySHA256"].items():
        if digest(ROOT / rel) != expected:
            raise ValueError(("Changed dependency", rel))
    sys.path.insert(0, str(RUNS / "rc12c-overnight-belief-20261201-v1"))
    import overnight as legacy
    sys.path.insert(0, str(RUNS / "rc17-private-reply-20261201-v2"))
    from estimate import summarize
    host = legacy.host
    host.HERE = HERE
    host.PLAN = {**PLAN, "panels": {f"{name}-{op}": panel for name in ("screen", "confirmation")
                                     for op, panel in PLAN[name].items()}}
    host.write(HERE / "progress.json", {"stage": "preflight"})
    for rel, expected in host.HARNESS.items():
        if digest(ROOT / "src" / rel) != expected:
            raise ValueError(("Changed referee or match runner", rel))
    for name, expected in {PLAN["base"]: PLAN["baseSHA256"], **PLAN["opponentHashes"]}.items():
        host.verify(ROOT / "release" / name, expected)
    host.check_seeds()
    host.write(HERE / "progress.json", {"stage": "build and package qualification"})
    prior=RUNS/PLAN["prerequisite"]
    if not (prior/'complete.json').is_file():raise ValueError('Decision study incomplete')
    verdict=json.loads(subprocess.check_output([sys.executable,prior/'report.py',prior],text=True))
    if not verdict['eligibleForFurtherEvaluation'] or sum(r['captured'] for r in verdict['colors'].values())!=16:
        raise ValueError(('Held-out gate failed',verdict))
    host.write(HERE/'prerequisite.json',verdict)
    candidate, sha = qualify(HERE, ROOT, PLAN, host, legacy.available)
    host.PLAN = PLAN
    host.acquire = legacy.available
    packages = {"candidate": candidate, "stock": ROOT / "release" / PLAN["base"]}
    stock_launch = host.launch

    def seeds(spec, pair, color):
        seed = spec["firstSeed"] + pair
        return seed, seed + PLAN["opponentSeedOffset"]

    def launch(slot, mode, item, specs):
        host.PACKAGE = packages[item[1]]
        return stock_launch(slot, mode, item, specs)

    def validate(mode, item, specs, lane):
        panel, arm, pair, color = item
        legacy.BASE, legacy.P = packages[arm], PLAN
        row = legacy.validate(mode, item, specs, lane)
        if min(row["candidateClock"], row["opponentClock"]) <= 0:
            raise ValueError(("Nonpositive clock", item))
        log = host.HERE / mode / panel / "metrics" / f"{arm}-{pair:03}-{color}.candidate.jsonl"
        turns = [json.loads(line) for line in log.read_text().splitlines()]
        row["weightedCapOpportunities"] = sum(t.get("droppedOnPath", 0)>0 and t.get("positions", 0)>1 for t in turns)
        return row

    host.seeds, host.launch, host.validate = seeds, launch, validate
    results = {}
    for name in ("safety", "screen", "confirmation"):
        specs = PLAN[name]
        host.HERE = legacy.HERE = HERE / name
        host.write(HERE / "progress.json", {"stage": name, "ledger": f"{name}/progress.json"})
        for opponent in specs:
            dest = host.HERE / "runners" / opponent
            dest.mkdir(parents=True)
            script = (ROOT / "src/runner.py").read_text()
            if script.count("else 'v7'") != 2:
                raise ValueError("Unknown runner competition identity")
            (dest / "runner.py").write_text(script.replace("else 'v7'", "else " + repr(opponent)))
            shutil.copy2(ROOT / "src/referee.py", dest / "referee.py")
        leases = []
        try:
            rows = host.play("safety" if name == "safety" else "field", specs, leases)
        finally:
            for _, handles in leases:
                for handle in handles:
                    handle.close()
        host.verify(candidate, sha)
        host.verify(packages["stock"], PLAN["baseSHA256"])
        for opponent in specs:
            host.verify(ROOT / "release" / opponent, PLAN["opponentHashes"][opponent])
        result = {op: summarize([r for r in rows if r["panel"] == op], spec) for op, spec in specs.items()}
        results[name] = result
        host.write(host.HERE / "decision.json", result)
        if name == "safety":
            totals = {color: sum(r["weightedCapOpportunities"] for r in rows if r["arm"] == "candidate" and r["color"] == color)
                      for color in ("white", "black")}
            host.write(host.HERE / "activation.json", totals)
            if min(totals.values()) == 0:
                raise ValueError(("No cap opportunity in safety games", totals))
        if name in ("screen", "confirmation"):
            panel = result["v10-rc19"]
            rate, gain = panel["scores"]["candidate"], panel["gain"]["mean"]
            passed = rate["points"] >= 110 and gain >= 0.03 if name == "screen" else (
                rate["mean"] > 0.60 and rate["ci95"][0] > 0.50 and gain > 0)
            if not passed:
                break
    host.write(HERE / "decision.json", {"results": results, "lastStage": name, "package": sha})
    host.write(HERE / "progress.json", {"stage": "complete", "lastStage": name})


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        with (HERE / "error.json").open("x") as receipt:
            json.dump({"error": repr(exc)}, receipt)
        raise
