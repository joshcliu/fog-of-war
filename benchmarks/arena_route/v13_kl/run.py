"""Queue the two frozen-v13 root-gadget arms and audit paired points on Sketch5."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import sys
import time
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = Path("/mnt/md0/jcliu/fow-arena-route")
MONITOR = ROOT / "runs/rc15-submitted-v13-20261210-control/queue_rc15_submitted_v13.py"
CPUS = "0-79,84-99,128-207,212-227"
COLORS = ("white", "black")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def state(stage, **fields):
    write(HERE / "state.json", dict(stage=stage, pid=os.getpid(), at=time.time(), **fields))


def check_seeds(plan):
    def ranges(start, count):
        return [(start + k, start + k + count - 1) for k in (0, 1_000_000)]
    wanted = ranges(plan["firstSeed"], plan["pairsPerArm"]) + ranges(plan["smokeSeed"], plan["smokePairs"])
    def overlaps(a, b):
        return max(a[0], b[0]) <= min(a[1], b[1])
    if any(overlaps(a, b) for i, a in enumerate(wanted) for b in wanted[i+1:]):
        raise ValueError("Overlapping seeds inside this study")
    paths = list((ROOT / "src/release").glob("plan*.json"))
    paths.extend((ROOT / "runs").glob("*/plan.json"))
    paths.extend((ROOT / "runs").glob("*/protocol.json"))
    for path in paths:
        if HERE in path.parents:
            continue
        other = json.loads(path.read_text())
        if not isinstance(other, dict):
            continue
        for key, num in (("firstSeed", "pairsPerArm"), ("smokeSeed", "smokePairs")):
            start, count = other.get(key), other.get(num)
            if isinstance(start, int) and isinstance(count, int):
                if any(overlaps(a, b) for a in wanted for b in ranges(start, count)):
                    raise ValueError(f"Seed conflict with {path}")


def current_owners():
    owners = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            args = (proc / "cmdline").read_bytes().decode().split("\0")
        except (FileNotFoundError, PermissionError, ProcessLookupError, UnicodeDecodeError):
            continue
        if any(Path(a).name == "queue-fv.sh" for a in args):
            owners.append(proc.name)
        elif "run" in args and any(Path(a).name in {"runner.py", "runner_spar.py"} for a in args):
            # The mixed-model runner has its own disjoint physical cores and their SMT siblings.
            if "--allowed-cpus" not in args or args[args.index("--allowed-cpus")+1] != "100-123,228-251":
                owners.append(proc.name)
    return sorted(owners)


def audit_turns(path, arm, candidate):
    measured = 0
    with path.open() as turns:
        for line in turns:
            row = json.loads(line)
            mode = row.get("posteriorMode")
            if row.get("truthLifted") or (row.get("truthShare") or 0) > 0:
                raise ValueError(f"Unexpected board disclosure in {path}")
            if mode is None:
                if candidate and row.get("decisionSource") == "search" and "carriedWorlds" in row and "rootWorlds" in row:
                    raise ValueError(f"Missing cold-roster diagnostics in {path}")
                continue
            count = row["posteriorSelected"]
            if (not candidate or mode != "cold" or count != min(128, row["positions"])
                    or not 1 <= count <= 128 or row["posteriorReused"] != 0
                    or row["rootWorlds"] != count or not 0 <= row["posteriorPriorMaxError"] <= 1e-8
                    or row["rootsEven"] != .5 or (arm == "KL" and row["pmax"] != 1)):
                raise ValueError(f"Unexpected search settings in {path}, decision {row.get('decision')}")
            measured += 1
    return measured


def audit(stage, plan):
    rows = [json.loads(line) for line in (stage / "rows.jsonl").read_text().splitlines()]
    expected = {(a,p,c) for a in plan["arms"] for p in range(plan["pairsPerArm"]) for c in COLORS}
    if (len(rows) != len(expected) or {(r["arm"],r["pair"],r["color"]) for r in rows} != expected
            or (stage / "infra.jsonl").exists()):
        raise ValueError("Incomplete, duplicated or unclean ledger")
    measured = dict.fromkeys(plan["arms"], 0)
    for r in rows:
        seed = plan["firstSeed"] + r["pair"]
        if (r["failedSide"] or r["infra"] or r["attempt"] != 1 or r["candidateSeed"] != seed
                or r["opponentSeed"] != seed+1_000_000 or min(r["candidateClock"], r["opponentClock"]) < 10
                or max(r["candidatePeakRssMiB"], r["opponentPeakRssMiB"]) > 4096):
            raise ValueError(f"Reliability or provenance failure for {r['arm']}/{r['pair']}/{r['color']}")
        stem = f"{r['arm']}-{r['pair']:03d}-{r['color']}"
        for side in ("candidate", "opponent"):
            measured[r["arm"]] += audit_turns(stage / "metrics" / f"{stem}.{side}.jsonl", r["arm"], side == "candidate")
    scores = json.loads((stage / "summary.json").read_text())
    if not all(measured.values()) or any(min(s["candidatePeakRssMiB"], s["opponentPeakRssMiB"]) <= 0 for s in scores.values()):
        raise ValueError("Missing search evidence or memory measurements")
    return rows, scores, measured


def run_stage(name, plan, helper):
    stage = HERE / name
    stage.mkdir()
    write(stage / "plan.json", plan)
    lanes = min(48, 4 * plan["pairsPerArm"])
    # The shared harness normally retries startup failures; preserve the first attempt here.
    entry = ("import sys; sys.path.insert(0, 'src'); import runner; "
             "runner.INFRA_ATTEMPTS=1; sys.argv=sys.argv[1:]; runner.main()")
    cmd = [plan["python"], "-B", "-c", entry, "src/runner.py", "run", "--plan", str(stage/"plan.json"),
           "--out", str(stage), "--lanes", str(lanes), "--min-lanes", "1", "--busy-limit", "1.01",
           "--allowed-cpus", CPUS]
    helper.OUT = stage
    with (stage/"runner.log").open("x") as log:
        process = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
        state(name, runnerPID=process.pid)
        try:
            reason = helper.monitor(process)
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
            code = process.wait()
    if code or reason:
        raise ValueError(f"{name}: {reason}, runner exit {code}")
    rows, scores, measured = audit(stage, plan)
    report = dict(arms=scores, measuredColdSearches=measured, ledgerSha256=digest(stage/"rows.jsonl"))
    if name == "match":
        lookup = {(r["arm"],r["pair"],r["color"]): r["points"] for r in rows}
        count = plan["pairsPerArm"]
        def paired(arm):
            return [sum(lookup[arm,p,c] for c in COLORS)/2 for p in range(count)]
        kl, legacy = paired("KL"), paired("LEGACY")
        diff = [a-b for a,b in zip(kl, legacy)]
        rng = random.Random(20261210)
        effects, direct = [], []
        for _ in range(20000):
            indices = rng.choices(range(count), k=count)
            effects.append(sum(diff[i] for i in indices)*100/count)
            direct.append(sum(kl[i] for i in indices)*100/count)
        def interval(values):
            values.sort()
            return [values[499], values[19499]]
        report["matchedDeltaPP"] = sum(diff)*100/count
        report["matched95PP"] = interval(effects)
        report["directKL95Percent"] = interval(direct)
        halves = [sum(block)*200/count for block in (kl[:count//2], kl[count//2:])]
        report["directKLHalvesPercent"] = halves
        report["advance"] = report["matched95PP"][0] > 0 and report["directKL95Percent"][0] > 50 and min(halves) > 50
    write(stage/"assessment.json", report)


def main():
    os.chdir(ROOT)
    plan = json.loads((HERE/"protocol.json").read_text())
    if HERE.name != plan["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Unexpected job directory or player flags")
    if digest(MONITOR) != plan["monitorSha256"] or digest(ROOT/"src/undo_watch.py") != plan["speedReaderSha256"]:
        raise ValueError("Changed monitor")
    spec = importlib.util.spec_from_file_location("validated_monitor", MONITOR)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    helper.verify_packages(plan)
    check_seeds(plan)
    source = Path(plan["opponentPackage"])
    candidate = Path(plan["candidatePackage"])
    shutil.copytree(source, candidate)
    with ZipFile(source.with_suffix(".zip")) as archive:
        for entry in archive.infolist():
            if not entry.is_dir() and archive.read(entry) != (candidate/entry.filename).read_bytes():
                raise ValueError(f"Candidate package mismatch in {entry.filename}")
    while owners := current_owners():
        state("queued", existingOwnerPIDs=owners)
        time.sleep(45)
    helper.verify_packages(plan)
    check_seeds(plan)
    smoke = dict(plan, firstSeed=plan["smokeSeed"], pairsPerArm=plan["smokePairs"])
    run_stage("smoke", smoke, helper)
    run_stage("match", plan, helper)
    state("complete")


if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        state("stopped for review", error=repr(exc))
        raise
