"""Time the sealed four-world private planner by itself on every eligible replay position."""
from collections import Counter
import json
from pathlib import Path
import platform
import random
from statistics import median
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read, save, sha
from reference.evaluator import Stockfish
from referee import FowBoard
from research.observation_planner import Simulator, fit


def measure(case, sealed, plan):
    # Reproduce the four sealed samples without loading an actual game position.
    spec = case["spec"]
    rng = random.Random(spec["simulationSeed"])
    rng.shuffle(list(range(case["distinct"])))
    draws = [rng.random() for _ in sealed["roots"]]
    setup = perf_counter()
    worlds = [FowBoard(fen) for fen in sealed["roots"]]
    model = RolloutOpponent(ROOT / plan["model"])
    engine = Stockfish(ROOT / plan["engine"])
    original = engine.engine.analyse
    def analyse(board, *args, **kwargs):
        return original(board, *args, game=object(), **kwargs)
    engine.engine.analyse = analyse
    startup = perf_counter() - setup
    try:
        start = perf_counter()
        simulator = Simulator(model, engine, spec["ply"])
        samples = []
        cumulative = []
        for board, draw in zip(worlds, draws, strict=True):
            samples.append({action: simulator.observe_reply(board, action, draw) for action in sealed["menu"]})
            cumulative.append(perf_counter() - start)
        first, _, values = fit(samples)
        elapsed = perf_counter() - start
        assert first == sealed["actions"]["diverse"] and values == sealed["diverseValues"]
        return dict(id=spec["id"], startupSeconds=startup, searchSeconds=elapsed, throughEachWorld=cumulative,
                    engineCalls=engine.calls, decisions=len(sealed["menu"])*len(samples))
    finally:
        engine.close()


def main():
    plan = read(ROOT / "benchmarks/plans/local-observation-planner-2026-11-15-v1.json")
    source = ROOT / plan["output"]
    out = ROOT / "results/local-observation-planner-cost-2026-11-15-v1"
    with compute_slot("time the frozen four-world planner"):
        out.mkdir(exist_ok=False)
        specs = [c for c in read(source/"cases.json") if c["status"] == "complete"]
        save(out/"design.json", dict(platform=platform.platform(), architecture=platform.machine(),
                cases=[c["spec"]["id"] for c in specs], clock="perf_counter wall, one planning worker",
                scope="Cold caches and one Stockfish thread per case. Search time excludes engine startup, belief reconstruction and loading. No arena latency or strength inference.",
                policy=sha(ROOT/plan["model"]), engine=sha(ROOT/plan["engine"]),
                planner=sha(ROOT/"research/observation_planner.py"), measurement=sha(Path(__file__))))
        rows = []
        for case in specs:
            sealed = read(source / case["spec"]["id"] / "private-plan.json")
            row = measure(case, sealed, plan)
            rows.append(row)
            with (out/"cases.jsonl").open("a") as stream:
                stream.write(json.dumps(row) + "\n")
        times = sorted(row["searchSeconds"] for row in rows)
        totals = Counter()
        for row in rows:
            totals.update(engineCalls=row["engineCalls"], modeledReplies=row["decisions"])
        report = dict(cases=len(rows), **totals, medianSeconds=median(times), p90Seconds=times[(9*len(rows)-1)//10],
                      maximumSeconds=max(times), within2s=sum(t<=2 for t in times),
                      within5s=sum(t<=5 for t in times), medianColdStartupSeconds=median(r["startupSeconds"] for r in rows))
        save(out/"result.json",report)
        print(json.dumps(report))


if __name__ == "__main__":
    main()
