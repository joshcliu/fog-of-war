"""Run matched Mac width probes after an exact native arithmetic gate."""
import json
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compiled_reach.wide_build import CONFIG, OUT, WORK, sha, write
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import replace

MEDIAN = statistics.median


def main():
    build = json.loads((OUT / "build.json").read_text())
    hashes = {k: v["extension"] for k, v in build["builds"].items()}
    assert hashes["compiled"] != hashes["fast"]
    # Linux reports virtual size *after* choosing the move. On macOS this
    # optional telemetry is unavailable, so mark it missing in the study copy.
    adapter = WORK / "package/benchmarks/misty_deadline_contract/adapter.py"
    if sys.platform == "darwin":
        original = "virtualBytes=int(Path('/proc/self/statm').read_text().split()[0])*os.sysconf('SC_PAGE_SIZE')"
        if original in adapter.read_text():
            adapter.write_text(replace(adapter.read_text(), original, "virtualBytes=None"))
    def run(label, mode, name, *args):
        dest = OUT / (name + ".json")
        native = WORK / label / "native"
        if dest.exists():
            row = json.loads(dest.read_text())
            assert row["native"] == hashes[label]
            if args:
                assert row["caseHash"] == sha(args[0])
            return row
        with (OUT / (name + ".log")).open("x") as log:
            subprocess.run([sys.executable, "-B", Path(__file__).with_name("wide_probe.py"), native,
                            mode, dest, *args], stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
        row = json.loads(dest.read_text())
        assert row["native"] == hashes[label]
        return row

    trials = {label: [] for label in hashes}
    for repeat in range(4):
        for label in (list(hashes) if repeat % 2 == 0 else list(reversed(hashes))):
            trials[label].append(run(label, "fixed", f"fixed-{repeat}-{label}"))
    ref = trials["compiled"][0]
    for rows in trials.values():
        for test in rows:
            assert test["oracle"]["passed"] and test["oracle"] == ref["oracle"]
            assert test["mutations"] == ref["mutations"]
            assert [g["hashes"] for g in test["graphs"]] == [g["hashes"] for g in ref["graphs"]]
    speed = [MEDIAN(r["graphs"][i]["seconds544"] for r in trials["compiled"]) /
             MEDIAN(r["graphs"][i]["seconds544"] for r in trials["fast"]) for i in range(len(ref["graphs"]))]
    parity = dict(oraclePasses=ref["oracle"]["passes"], mutationSnapshots=len(ref["mutations"]),
                  statesPerGraph=4, speedRatios=speed, medianSpeedup=MEDIAN(speed))
    if (OUT / "parity.json").exists():
        assert json.loads((OUT / "parity.json").read_text()) == parity
    else:
        write(OUT / "parity.json", parity)
    cases = sorted((ROOT / CONFIG["inputs"]).glob("case-*/private.json"))
    assert len(cases) == 16
    arms = CONFIG["arms"]
    rows = []
    for i, case in enumerate(cases):
        order = arms[i % 3:] + arms[:i % 3]
        matched = {}
        for mode in order:
            matched[mode] = run("fast" if mode == "fastRefine128" else "compiled", mode,
                                f"case-{i:02}-{mode}", case)
        assert len({(r["caseHash"], r["digest"], r["size"], r["rootHash"], tuple(r["legal"])) for r in matched.values()}) == 1
        rows.append(matched)
        print(f"case {i:02} completed", flush=True)
    eligible = [m for m in rows if m[arms[0]]["size"] >= 128]
    summary = {}
    for mode in arms:
        cohort = [m[mode] for m in eligible]
        total = [m[mode] for m in rows]
        clean = lambda r: (r["source"] in ("search","search_checkpoint") and r["error"] is None
                          and r["decisionSeconds"] <= r["budgetSeconds"] and r["treeNodes"] <= 8192
                          and r["rootCount"] == r["distinctRoots"] == min(128, r["size"])
                          and r["uci"]["restarts"] == r["uci"]["hardKills"] == 0)
        summary[mode] = dict(cleanAll=sum(map(clean, total)), eligible=len(cohort),
            medianIterations=MEDIAN(r["iterations"] for r in cohort),
            hit608=sum(r["iterations"] >= 608 for r in cohort),
            medianSeconds=MEDIAN(r["decisionSeconds"] for r in cohort),
            medianBudget=MEDIAN(r["budgetSeconds"] for r in cohort),
            allGuardIncomplete=sum(r["guardIncomplete"] for r in total),
            allKingGuardComplete=sum(r["kingGuardCompleted"] is True for r in total),
            changedMove=sum(m[mode]["move"] != m[arms[0]]["move"] for m in eligible),
            frozen=sum(r["frozenNodes"] is not None for r in cohort))
    write(OUT / "summary.json", dict(totalCases=len(rows), eligibleCases=len(eligible), arms=summary,
          code={p: sha(Path(__file__).with_name(p)) for p in ["wide_build.py", "wide_refine.py", "wide_probe.py", "wide_study.py"]}))


if __name__ == "__main__":
    with compute_slot(CONFIG["id"] + " probes"):
        main()
