"""Run the preregistered RC15 comparison after the current Sketch5 dose study."""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from zipfile import ZipFile


ROOT = Path("/mnt/md0/jcliu/fow-arena-route")
PLAN = Path(__file__).with_name("plan_rc15_submitted_v13.json").resolve()
OUT = ROOT / "runs/rc15-submitted-v13-20261210"
DOSE = ROOT / "runs/v12rc15-dose-spar"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_packages(plan):
    for name, expected in plan["archiveSha256"].items():
        directory = ROOT / "release" / name
        archive = directory.with_suffix(".zip")
        if digest(archive) != expected:
            raise ValueError(f"Archive changed: {name}")
        with ZipFile(archive) as package:
            for entry in package.infolist():
                if not entry.is_dir() and package.read(entry) != (directory / entry.filename).read_bytes():
                    raise ValueError(f"Extracted package differs: {name}/{entry.filename}")
    for name, key in [("runner.py", "runnerSha256"), ("referee.py", "refereeSha256")]:
        if digest(ROOT / "src" / name) != plan[key]:
            raise ValueError(f"{name} changed")


def check_seeds(plan):
    first = plan["firstSeed"]
    intervals = [(first + offset, first + offset + plan["pairsPerArm"] - 1)
                 for offset in (0, 1_000_000)]
    for path in (ROOT / "src/release").glob("plan*.json"):
        other = json.loads(path.read_text())
        if not isinstance(other, dict):
            continue
        start = other.get("firstSeed")
        pairs = other.get("pairsPerArm")
        if not isinstance(start, int) or not isinstance(pairs, int):
            continue
        for offset in (0, 1_000_000):
            for low, high in intervals:
                if max(low, start + offset) <= min(high, start + offset + pairs - 1):
                    raise ValueError(f"Seed overlap with {path.name}")


def wait_for_dose():
    pid = json.loads((DOSE / "manifest.jsonl").read_text().splitlines()[-1])["pid"]
    cmdline = Path(f"/proc/{pid}/cmdline")
    while cmdline.exists():
        try:
            args = cmdline.read_bytes().split(b"\0")
        except FileNotFoundError:
            break
        if not any(arg == b"runs/v12rc15-dose-spar" or arg == os.fsencode(DOSE) for arg in args):
            break
        time.sleep(15)


def monitor(process):
    next_speed = time.monotonic() + 300
    low_readings = 0
    while process.poll() is None:
        time.sleep(15)
        if process.poll() is not None:
            break
        infra = OUT / "infra.jsonl"
        rows = OUT / "rows.jsonl"
        if (infra.exists() and infra.stat().st_size) or (
            rows.exists() and any(json.loads(line).get("failedSide") for line in rows.read_text().splitlines() if line)
        ):
            return "worker error or forfeit"
        if time.monotonic() >= next_speed and rows.exists():
            reading = subprocess.check_output([sys.executable, "src/undo_watch.py", str(OUT)], text=True)
            print(reading.strip(), flush=True)
            sample = re.search(r"last 10 min: (\d+) speed (\d+) expansions", reading)
            if sample is None:
                return "unreadable speed measurement"
            count, speed = map(int, sample.groups())
            low_readings = low_readings + 1 if count >= 20 and speed < 1100 else 0
            if low_readings >= 2:
                return "two low-speed readings"
            next_speed = time.monotonic() + 300
    return None


def main():
    os.chdir(ROOT)
    plan = json.loads(PLAN.read_text())
    verify_packages(plan)
    check_seeds(plan)
    if OUT.exists():
        raise FileExistsError(OUT)
    print("Packages and runner verified. Queued behind v12rc15-dose-spar.", flush=True)
    wait_for_dose()
    verify_packages(plan)
    check_seeds(plan)
    OUT.mkdir()
    (OUT / "plan.json").write_bytes(PLAN.read_bytes())
    command = [plan["python"], "-B", "src/runner.py", "run", "--plan", str(PLAN), "--out", str(OUT),
               "--lanes", "48", "--min-lanes", "1", "--busy-limit", "1.01",
               "--allowed-cpus", "0-79,84-127,128-207,212-255"]
    env = {key: value for key, value in os.environ.items() if not key.startswith("FOW_")}
    with (OUT / "runner.log").open("x") as log:
        proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env)
        print(f"Started runner {proc.pid}", flush=True)
        try:
            reason = monitor(proc)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
            status = proc.wait()
    if status or reason:
        raise SystemExit(f"Stopped for review: {reason}, runner exit {status}")
    rows = [json.loads(line) for line in (OUT / "rows.jsonl").read_text().splitlines()]
    expected = {(arm, pair, color) for arm in plan["arms"] for pair in range(plan["pairsPerArm"])
                for color in ("white", "black")}
    if (len(rows) != len(expected) or {(r["arm"], r["pair"], r["color"]) for r in rows} != expected
            or any(r.get("failedSide") or r.get("infra") for r in rows) or (OUT / "infra.jsonl").exists()):
        raise SystemExit("Incomplete or unclean ledger; retain all evidence for review")
    with (OUT / "paired.txt").open("x") as report:
        subprocess.run([sys.executable, "src/study_pairs.py", "BONUS_OFF", str(OUT)], stdout=report, check=True)
    scores = json.loads((OUT / "summary.json").read_text())
    for arm, summary in scores.items():
        games = [row for row in rows if row["arm"] == arm]
        midpoint = plan["pairsPerArm"] // 2
        summary["pointsByHalf"] = [sum(row["points"] for row in games if (row["pair"] < midpoint) == early)
                                   for early in (True, False)]
        summary["minimumClockSeconds"] = min(min(row["candidateClock"], row["opponentClock"]) for row in games)
    direct = scores["RC15"]
    reliable = all(s["minimumClockSeconds"] >= 10 and
                   0 < s["candidatePeakRssMiB"] <= 4096 and 0 < s["opponentPeakRssMiB"] <= 4096
                   for s in scores.values())
    decision = (reliable and direct["pairedBootstrap95"][0] > 50
                and min(direct["pointsByHalf"]) > plan["pairsPerArm"] / 2)
    assessment = {"directGatePassed": decision, "arms": scores, "ledgerSha256": digest(OUT / "rows.jsonl")}
    (OUT / "assessment.json").write_text(json.dumps(assessment, indent=2) + "\n")
    print(f"Complete, {len(rows)} games. Ledger SHA-256 {digest(OUT / 'rows.jsonl')}", flush=True)


if __name__ == "__main__":
    main()
