"""Paired, local, fixed-history timing of visibility reuse in the fast v7 updater."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile

from benchmarks.compute_slot import compute_slot
from benchmarks.v7_belief_tail import engine_study as engine

HERE = Path(__file__).resolve().parent
replace_once = engine.replace_once


def build(plan, folder):
    source = engine.make_source(plan)
    source = replace_once(source, "template<bool Batch, bool Collect>\nstatic int engineObserve(void* p, const char* view, double seconds)",
        (HERE / "view_delta.hpp").read_text() +
        "\nstatic uint64_t rejected = 0, reused = 0;\n"
        "template<bool Batch, bool Collect, bool Reuse = false>\n"
        "static int engineObserve(void* p, const char* view, double seconds, const ViewDelta* delta = nullptr)")
    source = replace_once(source, "auto add = [&](const State& child, bool check, bool mover)",
                          "auto add = [&](const State& child, bool check, bool mover, bool certified = false)")
    source = replace_once(source, "if (!evidence.accepts(child, check, mover)) return;", """
            if (certified) {
                if (child.halfmove >= 100) return;
                if (evidence.pieces[5] & evidence.colors[mover]) {
                    if (!survived(child, mover)) return;
                } else if (!(child.pieces[5] & child.colors[mover]) || !(child.pieces[5] & child.colors[!mover])) return;
            } else if (!evidence.accepts(child, check, mover)) return;""")
    source = replace_once(source, "auto emit = [&](Move m) { add(apply(s,m), true, !pool.side); };", """
            auto emit = [&](Move m) {
                if constexpr (Reuse) {
                    auto verdict = delta->classify(s, m);
                    if (verdict == ViewDelta::reject) {
                        ++rejected;
                        if ((++pool.generated & 4095) == 0) checkpoint();
                        return;
                    }
                    if (verdict == ViewDelta::sameView) {
                        ++reused;
                        add(apply(s,m), true, !pool.side, true);
                        return;
                    }
                }
                add(apply(s,m), true, !pool.side);
            };""")
    (folder / "belief.cpp").write_text(source)
    probe = folder / "driver.cpp"
    probe.write_bytes((HERE / "view_delta_probe.cpp").read_bytes())
    binary = folder / "probe"
    subprocess.run(["c++", "-std=c++17", "-O3", str(probe), "-o", str(binary)], check=True)
    return binary, sha256(source.encode()).hexdigest()


def run(output):
    plan = json.loads(engine.PLAN.read_bytes())
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        binary, source_hash = build(plan, Path(tmp))
        checks = int(subprocess.check_output([binary, "contract"], text=True))
        result = dict(platform=platform.platform(), sourceSha256=source_hash, binarySha256=engine.digest(binary),
                      driverSha256=engine.digest(HERE / "view_delta_probe.cpp"), rosterSha256=engine.digest(engine.PLAN),
                      visibilityContractComparisons=checks, cases=[])
        for index, case in enumerate(plan["cases"]):
            transcript = engine.transcript(case)
            reference = None
            trials = []
            order = ("fast", "delta", "delta", "fast") if index % 2 == 0 else ("delta", "fast", "fast", "delta")
            for mode in order:
                proc = subprocess.run([binary, mode, case["side"], str(case["seed"])], input=transcript,
                                      capture_output=True, text=True, check=True)
                (output / f"{index:02}-{len(trials)}-{mode}.txt").write_text(proc.stdout)
                rows = [line.split() for line in proc.stdout.splitlines()]
                assert len(rows) == len(transcript.splitlines())
                audit = [row[1:7] for row in rows]
                if reference is None:
                    reference = audit
                assert audit == reference, (index, mode, "ordered active/reserve, overflow or generated count")
                assert list(map(int, (rows[-1][1], rows[-1][3], rows[-1][5]))) == [
                    case["positions"], case["reserve"], case["overflows"]]
                times = [float(row[0]) for row in rows]
                trials.append(dict(mode=mode, target=sum(times[-2:]), prefix=sum(times),
                                   candidates=int(rows[-1][6]), rejected=int(rows[-1][7]), reused=int(rows[-1][8])))
            result["cases"].append(dict(group=case["group"], folder=case["folder"], turn=case["turn"],
                                        operations=len(reference), trials=trials))
            print(f"Verified {index+1}/{len(plan['cases'])} paired private histories", flush=True)
            engine.save(output / "progress.json", result)
    for group in ("overflow", "belowCap", "ordinary"):
        cases = [c for c in result["cases"] if c["group"] == group]
        result[group] = {mode: {key: sum(statistics.mean(t[key] for t in c["trials"] if t["mode"] == mode)
                                          for c in cases) for key in ("target", "prefix", "candidates", "rejected", "reused")}
                         for mode in ("fast", "delta")}
    engine.save(output / "result.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with compute_slot("local private-view-delta paired replay"):
        run(args.output)
