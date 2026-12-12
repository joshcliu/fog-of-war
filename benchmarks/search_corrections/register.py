"""Assign all splits, target turns, actor seeds and budgets before sampling games."""
from datetime import datetime, timezone
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha


def main():
    design = "benchmarks/plans/private-search-corrections-design-2026-11-14.json"
    base = read(ROOT / "benchmarks/plans/sketch5-opponent-portfolio-2026-11-14-v1.json")
    roster_name = "benchmarks/plans/sketch5-catastrophe-goal-roster-2026-11-06-v1.json"
    roster = read(ROOT / roster_name)
    cases = []
    for i in range(96):
        # Each block of four balances both seats within each opponent.
        seat = i % 2
        cases.append(dict(index=i, id=f"parent-{i:03d}", split="discovery" if i < 48 else "validation" if i < 64 else "test",
                          opponent="release" if i % 4 < 2 else "misty-resolve", side=("white", "black")[seat],
                          ply=(28, 40, 52)[(i // 4) % 3] + seat, seed=2111530000 + 16*i,
                          solveSeed=2111540000+i, branchSeeds=[2111550000 + 16*i + 2*r for r in range(4)]))
    uid = "sketch5-private-search-corrections-2026-11-14-v1"
    sources = [str(p.relative_to(ROOT)) for p in sorted((ROOT / "benchmarks/search_corrections").glob("*.py"))]
    sources += [design, roster_name, "scripts/remote_search_corrections.py", "scripts/learning/search_corrections_worker.py",
                "scripts/learning/process_tree.py", "scripts/remote_compute.py", "scripts/remote_worker.py",
                "benchmarks/guard_monotonic_games/run.py", "benchmarks/sketch5_parallel.py",
                "benchmarks/belief_value/data.py", "benchmarks/compute_slot.py", "benchmarks/continuation_value/study_v3.py",
                "benchmarks/continual_search/startup_admission.py", "benchmarks/misty_rules_baselines/turn_isolation.py",
                "benchmarks/misty_validation/contracts.py", "benchmarks/opponent_portfolio/policy.py",
                "benchmarks/private_reply_value/probe.py", "vendor/mit-starter/referee.py"]
    manifest = base["payload"] + "/package-manifest.json"
    plan = dict(id=uid, status="registered", registeredAt=datetime.now(timezone.utc).isoformat(),
                output="results/"+uid, runner="benchmarks/search_corrections/study.py", resourceProfile="learning-rss-v1",
                rosterPlan=roster_name, resources=dict(maximumWorkers=32), gpus=[], wallSeconds=5400, parentWallSeconds=850,
                python=base["python"], nativePython=base["nativePython"], payload=base["payload"], cases=cases,
                hashes={p:sha(ROOT / p) for p in sources}, remoteHashes={manifest:sha(ROOT / manifest),
                roster["manifest"]:roster["bots"]["misty-resolve"]["runtimeManifestSha256"]},
                design=design, method="Generate genuinely fresh private histories with the arena archive and frozen Resolve at 180+2, official rules and turn isolation. Play the target decision once on its true warm stream, preserving both private prefixes and the referee prefix separately. Exclude ended games and cases with no legal alternate satisfying the original complete independent guard and value band. No replacements or target adjustment.",
                teacher="Cold matched solves on identical private prefix and seed, 1x current budget/8192 tree ceiling versus 4x current budget/32768 ceiling; unchanged root count, leaf evaluator and all other rules. Verify sampled roots agree and completed finite values exist for both shortlisted moves. Teacher chooses alternate on strictly positive action-value gap, otherwise keep original. Incomplete comparisons retain baseline. Tie goes to submitted. Record actual nodes, iterations, runtime and disagreement with the equal-budget re-solve.",
                stages="Run discovery only; never open reserved validation/test. Require >=8 teacher changes among the 48 selected families before terminal collection. If achieved, compare both actions with matched four repeats against each frozen opponent as in the design, independent repeat gate before fitting. No upload. Preserve all infrastructure failures and stop on integrity errors.")
    save(ROOT / "benchmarks/plans" / (uid+".json"), plan)
    print(uid, len(cases))


if __name__ == "__main__":
    main()
