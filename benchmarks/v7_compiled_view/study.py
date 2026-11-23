"""Measure compiled private-view matching inside the frozen v7 belief update."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, record):
    path.write_text(json.dumps(record, indent=2) + "\n")


def release_belief(plan):
    archive = ROOT / plan["archive"]
    if sha(archive) != plan["archiveSha256"]:
        raise ValueError("Frozen v7 archive differs")
    with zipfile.ZipFile(archive) as package:
        belief = package.read("native/belief.cpp")
    return belief


def build(out, plan, belief):
    if hashlib.sha256(belief).hexdigest() != plan["beliefSha256"]:
        raise ValueError("Frozen belief source differs")
    original = belief.decode()
    begin = original.index("int fb_observe(")
    end = original.index("int fb_move(", begin)
    update = original[begin:end]
    predicate = "child.halfmove>=100 || (check&&!survived(child,mover)) || !evidence.matches(child)"
    if update.count(predicate) != 1 or update.count("Evidence evidence(") != 1:
        raise ValueError("Unsupported frozen filter")
    variant = update.replace("int fb_observe(", "static int compiled_observe(").replace(
        "Evidence evidence(", "CompiledView evidence(").replace(predicate, "!evidence.accepts(child,check,mover)")
    dispatch = """
    const char* option = std::getenv("FOW_COMPILED_VIEW");
    if (option && std::strcmp(option, "1") == 0) return compiled_observe(p,view,seconds);
"""
    source = original[:begin] + variant + update.replace("{", "{" + dispatch, 1) + original[end:]
    source = '#include <cstdlib>\n' + source.replace('extern "C" {', (HERE / "compiled_view.hpp").read_text() + '\nextern "C" {', 1)
    (out / "belief.cpp").write_text(source)
    probe_path = ROOT / "benchmarks/v6_belief_parallel/probe.cpp"
    # Keep the original probe's real main (implicit return 0 is specific to main).
    probe = probe_path.read_text().replace("(parallel?parallel_observe:fb_observe)", "fb_observe")
    probe = probe.replace("    if(argc!=4) return 2;",
        '    if(argc==2 && std::string(argv[1])=="contract") return runContract();\n    if(argc!=4) return 2;')
    (out / "driver.cpp").write_text('#include "belief.cpp"\n' + (HERE / "contract.cpp").read_text() + probe)
    binary = out / "probe"
    subprocess.run(["c++", "-std=c++17", "-O3", "-Werror=return-type", str(out / "driver.cpp"), "-o", str(binary)], check=True)
    write_json(out / "build.json", dict(system=platform.platform(), compiler=subprocess.check_output(
        ["c++","--version"], text=True).splitlines()[0], files={str(p.relative_to(ROOT)): sha(p) for p in
        [HERE / x for x in ("study.py","contract.cpp","compiled_view.hpp","protocol.json")] +
        [probe_path, out / "belief.cpp", out / "driver.cpp", binary]}))
    return binary


def diagnose(plan, out, belief):
    prior = json.loads((ROOT / plan["casesFrom"]).read_text())
    out.mkdir(exist_ok=False)
    shutil.copy(HERE / "protocol.json", out / "protocol.json")
    binary = build(out, plan, belief)
    inputs = []
    contract = []
    for case in prior["cases"]:
        folder = ROOT / case["folder"]
        for name in ("spec.json", "replay.json.gz"):
            path = folder / name
            if sha(path) != prior["remoteHashes"][str(path.relative_to(ROOT))]:
                raise ValueError("Input hash differs: " + str(path))
        with gzip.open(folder / "replay.json.gz", "rt") as stream:
            frames = json.load(stream)["frames"]
        for frame in frames:
            contract.append(" ".join([frame["move"] or "start", frame["white"], frame["black"]]))
        side = case["side"]
        seed = json.loads((folder / "spec.json").read_text())[side + "Seed"]
        events, turn, start = [], 0, 0
        for ply, frame in enumerate(frames[:-1]):
            events.append(frame[side])
            if ply % 2 == int(side == "black"):
                turn += 1
                if turn == case["turn"]:
                    break
                start = len(events)
                events.append("move " + frames[ply + 1]["move"])
        if turn != case["turn"]:
            raise ValueError("Incomplete fixture")
        inputs.append((case, seed, events, start))
    checked = subprocess.run([binary, "contract"], input="\n".join(contract), text=True,
                             capture_output=True)
    if checked.returncode:
        (out / "contract-failure.txt").write_text(checked.stderr)
        raise RuntimeError(checked.stderr)
    tests, supported = map(int, checked.stdout.split())
    write_json(out / "contract.json", dict(refereeFrames=len(contract), comparisons=tests, compatible=supported))
    results = []
    for i, (case, seed, events, start) in enumerate(inputs):
        dest = out / str(i)
        dest.mkdir()
        reference, trials = None, []
        for j, mode in enumerate(("off","on","on","off") if i % 2 == 0 else ("on","off","off","on")):
            env = os.environ.copy()
            env.pop("FOW_COMPILED_VIEW", None)
            if mode == "on":
                env["FOW_COMPILED_VIEW"] = "1"
            run = subprocess.run([binary, mode, case["side"], str(seed)], env=env,
                                 input="\n".join(events) + "\n", text=True, capture_output=True, timeout=1800)
            (dest / f"{j}-{mode}.txt").write_text(run.stdout)
            if run.returncode:
                (dest / "failure.txt").write_text(run.stderr)
                raise RuntimeError(run.stderr)
            rows = [line.split() for line in run.stdout.splitlines()]
            keys = [row[2:] for row in rows]
            if reference is None:
                reference = keys
            if keys != reference or len(keys) != len(events):
                raise ValueError(f"Ordered digests or counters differ at case {i}, trial {j}")
            if platform.system() == "Linux":
                archive = ROOT / prior["output"] / str(i)
                stored = next(archive.glob("*-one.txt")).read_text().splitlines()
                if keys != [line.split()[2:] for line in stored]:
                    raise ValueError("Frozen Linux reference differs")
            if (int(rows[-1][5]), int(rows[-1][9])) != (case["expectedPositions"],case["expectedOverflows"]):
                raise ValueError("Final pool differs from the archived replay")
            times = [float(row[0]) for row in rows]
            trials.append(dict(mode=mode,target=sum(times[start:]),prefix=sum(times),
                               early=sum(times[:6]),maxRSSNative=max(int(row[1]) for row in rows)))
        means = {mode: statistics.mean(t["target"] for t in trials if t["mode"] == mode) for mode in ("off","on")}
        result = dict(case=case,trials=trials,seconds=means,operations=len(events),
                      finalSpare=int(rows[-1][7]),transcriptSha256=hashlib.sha256(
                          ("\n".join(events)+"\n").encode()).hexdigest())
        write_json(dest / "result.json", result)
        results.append(result)
    total = {mode: sum(r["seconds"][mode] for r in results) for mode in ("off","on")}
    reduction = 1 - total["on"] / total["off"]
    faster = sum(r["seconds"]["on"] < r["seconds"]["off"] for r in results)
    write_json(out / "result.json", dict(cases=results,totalSeconds=total,reduction=reduction,
                                          faster=faster,qualifies=reduction >= .15 and faster >= 3))


def main():
    plan = json.loads((HERE / "protocol.json").read_text())
    with compute_slot(plan["id"]):
        diagnose(plan, ROOT / plan["output"], release_belief(plan))


if __name__ == "__main__":
    main()
