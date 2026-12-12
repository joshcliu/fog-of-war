"""Measure an exact private reply-scoring optimization on engineering fixtures."""
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import replace
from benchmarks.strategic_options.history_plans import weighted_solver
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.survey import HERE, model_paths
from benchmarks.submission_composition.study import read, sha


def build(source, folder):
    code = source.read_text()
    start = code.index("std::vector<Reply> responses(")
    end = code.index("const double piece_value[]", start)
    code = code[:start] + (HERE / "private_responses.hpp").read_text() + "\n" + code[end:]
    code = replace(code, "    for (const auto& reply : responses(b, choices, logits, head)) {",
                   """    const auto replies = responses(b, choices, logits, head);
    const double before = board_value(b, hero);
    for (size_t i=0; i<replies.size(); ++i) {
        const auto& reply = replies[i];""")
    code = replace(code, " : board_value(child, hero);", """ :
                    (choices[i].promotion < 0 && child.colors[hero] == b.colors[hero]
                     ? before : board_value(child, hero));""")
    cpp, lib = folder / "reply-throughput.cpp", folder / "reply-throughput.so"
    cpp.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-shared", "-fPIC", "-I", HERE, cpp, "-o", lib], check=True)
    return lib


def compare(out, reference, candidate, fixtures):
    engines = [Options(lib, *model_paths()) for lib in (reference, candidate)]
    rows = []
    for i, path in enumerate(fixtures):
        case = read(ROOT / path)
        worlds = case["row"]["roots"]
        weights = [1 + j % 5 for j in range(len(worlds))]
        weighted = [weighted_solver(engine, weights) for engine in engines]
        times = [[], []]
        result = [None, None]
        for order in ((i % 2, 1-i % 2), (1-i % 2, i % 2)):
            for which in order:
                t = monotonic()
                value, reason = weighted[which].evaluate(worlds, case["view"], case["chosen"], t+8.)
                times[which].append(monotonic()-t)
                assert reason == "complete" and value is not None
                assert result[which] is None or value == result[which]
                result[which] = value
        left, right = result
        assert left["edges"] == right["edges"] and left["live"] == right["live"]
        assert abs(left["terminal"]-right["terminal"]) < 1e-11
        assert abs(left["value"]-right["value"]) < 1e-11
        assert left["byView"].keys() == right["byView"].keys()
        for view, (move, mass) in left["byView"].items():
            other, weight = right["byView"][view]
            assert other == move and abs(mass-weight) < 1e-11
        rows.append(dict(fixture=path, branches=len(left["byView"]), before=median(times[0]), after=median(times[1])))
    ratio = median(r["after"]/r["before"] for r in rows)
    report = dict(passed=ratio<=.80, pairedTimeRatio=ratio, conditionalMoves=sum(r["branches"] for r in rows), rows=rows)
    write_new(out / "review.json", report)
    return report


if __name__ == "__main__":
    with compute_slot("compare optimized privately modeled replies against the exact original"):
        spec = read(HERE / "reply-throughput.json")
        out = ROOT / "results" / spec["id"]
        out.mkdir(exist_ok=False)
        write_new(out / "protocol.json", spec)
        parent = ROOT / "results/local-history-weighted-strategic-plans-2026-11-17-v1"
        fixtures = read(ROOT / "benchmarks/plans/sketch5-strategic-options-fast-2026-11-17-rc1.json")["fixtures"]
        lib = build(parent / "after.cpp", out)
        files = [Path(__file__), HERE / "private_responses.hpp", HERE / "reply-throughput.json",
                 parent / "after.cpp", parent / "after.so", lib, *model_paths(), *(ROOT / f for f in fixtures)]
        write_new(out / "pins.json", {str(f.relative_to(ROOT)): sha(f) for f in files})
        report = compare(out, parent / "after.so", lib, fixtures)
        print(report["passed"], report["pairedTimeRatio"], report["conditionalMoves"])
