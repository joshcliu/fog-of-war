"""Split a complete decision by the player's future private observations."""
from pathlib import Path
from statistics import median, quantiles
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import replace
from benchmarks.strategic_options.history_plans import root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.reserve_panel import LIBRARY, LOCAL
from benchmarks.strategic_options.survey import HERE, model_paths
from benchmarks.submission_composition.study import read, save, sha


def build(base, out):
    previous, signature, fn = base.read_text().partition('extern "C" int weighted_evaluate(')
    assert signature and fn.count("int weighted_evaluate(") == 0
    fn = replace(fn, "std::map<std::pair<std::string,std::string>,Group> groups;", "Observations groups;")
    fn = replace(fn, "const auto followups=menu(child);", "auto followups=menu(child);")
    fn = replace(fn, ".add(child,mass,followups,logits,head,budget);",
                 ".transitions.push_back({child,mass,std::move(followups)});")
    fn = replace(fn, "*size=0;", "solve_observations(groups,logits,head,budget);\n        *size=0;")
    source = out / "two-workers.cpp"
    source.write_text(previous + '#include "observation_workers.hpp"\n' + signature + fn)
    lib = source.with_suffix(".so")
    subprocess.run(["c++", "-O3", "-std=c++17", "-shared", "-fPIC", "-pthread", "-I", HERE, source, "-o", lib], check=True)
    return lib


def benchmark():
    design = HERE / "observation-workers.json"
    spec = read(design)
    out = ROOT / "results" / spec["id"]
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", spec)
    lib = build(LIBRARY.with_suffix(".cpp"), out)
    engines = [Options(path, *model_paths()) for path in (LIBRARY, lib)]
    cases = read(ROOT / spec["source"])[:32]
    sealed = read(LOCAL / "reference.json")[:32]
    rows = []
    for i, (case, expected) in enumerate(zip(cases, sealed, strict=True)):
        row, views = case["row"], case["views"]
        prior = tracker(case["side"] == "white")
        for v in views:
            prior.observe(v)
        weights = root_weights(prior, row["roots"])
        arms = [weighted_solver(engine, weights) for engine in engines]
        times = [[], []]
        oracle = None
        for which in [i % 2, 1-i % 2, 1-i % 2, i % 2]:
            start = monotonic()
            report, policy = arms[which].decide(row, views[-1], start + 15)
            times[which].append(monotonic() - start)
            assert report["move"] == expected["move"] and report["values"].keys() == expected["values"].keys()
            assert all(abs(v - expected["values"][m]) < 1e-9 for m, v in report["values"].items())
            result = report, policy
            if oracle is None:
                oracle = result
            assert result == oracle, (i, which)
        expired, cause = arms[1].evaluate(row["roots"], views[-1], row["move"], monotonic() - .01)
        assert expired is None and cause == "deadline"
        rows.append(dict(index=i, roots=len(weights), policies=sum(map(len, oracle[1].values())),
                         move=oracle[0]["move"], seconds=times))
    ratios = [median(r["seconds"][1])/median(r["seconds"][0]) for r in rows]
    ratio = median(ratios)
    summary = dict(positions=len(rows), policyEntries=sum(r["policies"] for r in rows),
                   medianRatio=ratio, medianSeconds=[median(median(r["seconds"][k]) for r in rows) for k in (0, 1)],
                   p90Ratio=quantiles(ratios,n=10,method="inclusive")[8], exact=True, passed=ratio <= .8)
    save(out / "review.json", dict(summary,rows=rows))
    files = [Path(__file__), design, HERE / "observation_workers.hpp", LIBRARY, LIBRARY.with_suffix(".cpp"),
             lib, ROOT / spec["source"], LOCAL / "reference.json", *model_paths()]
    save(out / "pins.json", {str(p.relative_to(ROOT)):sha(p) for p in files})
    print(summary)


if __name__ == "__main__":
    with compute_slot("compare two-core exact search across future private observations"):
        benchmark()
