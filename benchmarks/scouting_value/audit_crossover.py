"""Audit the stopped first-move/continuation crossover without restarting any game."""
import ast
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as audit_startups
from benchmarks.scouting_value.continuation_crossover import package
from benchmarks.submission_composition.study import read, save, sha


def launcher_label(launcher):
    """The frozen launcher writes its own label once as a literal in a dict."""
    fields = [kw.value.value for kw in ast.walk(ast.parse(launcher.read_text()))
              if isinstance(kw, ast.keyword) and kw.arg == "candidate"
              and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str)]
    assert len(fields) == 1
    return fields[0]


def main(plan_path):
    plan = read(plan_path)
    folder = ROOT / plan["output"]
    assert plan == read(folder / "protocol.json")
    indices = plan["pilots"]
    progress = list(map(json.loads, (folder / "progress.jsonl").read_text().splitlines()))
    assert sorted(row["index"] for row in progress if row["ok"]) == indices
    assert {str(p.name) for p in folder.glob("branch-*")} == {f"branch-{i:04d}" for i in indices}
    assert (folder/"failure.json").exists()
    pins = read(folder/"pins.json")
    for name, expected in plan["hashes"].items():
        assert sha(ROOT/name) == pins[name] == expected
    sources = Counter()
    errors = []
    histories = {}
    restores = {}
    labels = {}
    digests = {}
    overruns = 0
    totals = Counter()
    for i in indices:
        job = plan["jobs"][i]
        case = plan["cases"][str(job["parent"])]
        branch = folder / f"branch-{i:04d}"
        sources.update(wire_check(plan, folder, job))
        replay = read(branch/"result.json")
        result = replay["result"]
        totals[result] += 1
        digests[i] = sha(branch/"result.json")
        key = job["parent"], job["opponent"], job["repeat"]
        receipt = replay["receipt"]
        history = {side:item["history"] for side,item in receipt.items()}
        assert histories.setdefault(key, history) == history
        assert restores.setdefault((*key,job["continuer"]), receipt) == receipt
        for side in ("white", "black"):
            side_dir = branch/side
            pkg = package(plan,job) if side == case["side"] else plan["payload"]
            is_fogitos = side == case["side"] or job["opponent"] == "release"
            if is_fogitos:
                command = read(side_dir/"command.json")
                installed = Path(command[command.index("--payload")+1])
                # Exact server root comes from the registered job command's environment.
                state = read(ROOT/"results/remote-jobs"/plan["id"]/"state.json")
                env_path = next(v for v in state["command"] if v.startswith("PATH="))
                remote_root = Path(env_path.removeprefix("PATH=").split(":")[0]).parents[1]
                assert installed == remote_root/pkg
                launcher = ROOT/pkg/"launch.py"
                manifest_path = ROOT/pkg/"package-manifest.json"
                manifest = read(manifest_path)
                assert sha(manifest_path) == pins[str(manifest_path.relative_to(ROOT))]
                assert sha(launcher) == pins[str(launcher.relative_to(ROOT))] == manifest["files"]["launch.py"]["sha256"]
                logged = read(side_dir/"metrics.launch.json")["candidate"]
                assert logged == launcher_label(launcher)
                labels[pkg] = dict(manifest=manifest["candidate"], launch=logged)
            for event in map(json.loads,(side_dir/"private-rpc.jsonl").open()):
                response = event["value"]
                if event["direction"] != "output" or "row" not in response:
                    continue
                row = response["row"]
                if is_fogitos and row["source"] in ("search", "search_checkpoint"):
                    assert ("threatReply" in row) == (pkg == plan["tacticalPayload"])
                overruns += row["decisionSeconds"] > row["budgetSeconds"] + .05
                if row.get("error"):
                    errors.append(dict(branch=i,side=side,ply=response["ply"],move=row["move"],
                        source=row["source"],error=row["error"],decisionSeconds=row["decisionSeconds"],
                        budgetSeconds=row["budgetSeconds"],iterations=row["iterations"],
                        currentWorlds=row["currentWorlds"],rootCount=len(row["roots"]),
                        gameResult=result))
    starts = audit_startups(sorted(folder.glob("branch-*/*/startup.jsonl")), 1)
    assert starts["initializations"] == 2*len(indices) and starts["maximumConcurrentStartup"] == 1
    summary = dict(study=plan["id"], status="stopped before main batch", planned=len(plan["jobs"]),
                   pilotsCompleted=len(indices), unplayed=len(plan["jobs"])-len(indices), actorLabels=labels,
                   verifiedPlies=sum(sources.values()), sources=sources, exits=len(indices)*2, starts=starts["initializations"],
                   internalOverruns=overruns, internalErrors=errors, terminalCounts=totals,
                   localPlanPins=len(plan["hashes"]), serverPins=len(pins), resultHashes={str(i):v for i,v in digests.items()},
                   originalFailure=read(folder/"failure.json"), originalProtocol=sha(plan_path), auditor=sha(Path(__file__)))
    path=ROOT/"results/local-continuation-crossover-pilot-audit-2026-11-18-v1.json"
    if path.exists():
        assert read(path) == summary
    else:
        save(path, summary)
    print(summary["verifiedPlies"], "verified plies;",len(errors),"internal errors;",overruns,"overruns")


if __name__ == "__main__":
    with compute_slot("Independent audit of all closed pilot branches"):
        main(Path(sys.argv[1]))
