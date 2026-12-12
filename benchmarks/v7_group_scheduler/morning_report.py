"""Fetch the registered overnight job and publish its verified local result."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

from audit_admission import audit, ROOT
from review import read

JOB = "sketch5-v7-group-scheduler-readiness-2026-11-23-v1"
OUT = ROOT / "results" / JOB
ARCHIVE = ROOT / "results/sketch5-v7-group-scheduler-overnight-2026-11-23-v1/fogitos-group-learned-rc1.zip"
REPORT = ROOT / "docs/v7-group-scheduler-morning.md"


def remote(*arguments):
    result = subprocess.run([sys.executable, str(ROOT / "scripts/remote_compute.py"), *arguments],
                            cwd=ROOT, capture_output=True, text=True, timeout=240)
    if result.returncode:
        raise RuntimeError("Sketch5 fetch or status unavailable; detached matches can continue")
    return result.stdout


def snapshot(state, checked):
    lines = ["# Overnight Fogitos checkpoint comparison", "", f"Last verified {checked} UTC. Sketch5 state is **{state}**.", "",
             "Each tested package faces submitted v7 on the same openings in both colors at 180+2. A win earns one point and a draw earns half.", ""]
    stages = []
    for stage in ("safety", "screen", "confirm", "field", "replication"):
        rows = [read(f) for f in sorted((OUT / stage).glob("*/audited.json"))]
        if not rows:
            continue
        complete = (OUT / (stage + "-summary.json")).exists()
        label = "complete" if complete else "partial"
        if complete and len(rows) != len(read(OUT / (stage + "-roster.json"))):
            raise ValueError("Incomplete local stage fetch")
        stages.append((stage, rows))
        lines += [f"## {stage.title()} ({label})", "",
                  "| Opponent | Candidate | Points | Games | Forfeits, either seat |", "| --- | --- | ---: | ---: | ---: |"]
        cells = defaultdict(Counter)
        for r in rows:
            cell = cells[r["opponent"], r["arm"]]
            cell.update(points=r["points"], games=1, failures=int(bool(r["forfeit"])))
        for (opp, mode), cell in sorted(cells.items()):
            lines.append(f"| {opp} | {mode} | {cell['points']:g} | {cell['games']} | {cell['failures']} |")
        lines.append("")
    terminal = state not in ("running", "queued")
    if terminal and (OUT / "result.json").exists():
        try:
            verified = audit(JOB)
        except Exception:
            lines += ["The remote study is terminal. Independent replay and package verification needs review.", ""]
            write_report(lines)
            raise
        audit_file = OUT / "independent-local-audit.json"
        data = json.dumps(verified, indent=2) + "\n"
        if audit_file.exists():
            assert audit_file.read_text() == data
        else:
            audit_file.write_text(data)
        result = read(OUT / "result.json")
        if verified["qualified"]:
            name = result["packages"][result["selected"]]["archive"]
            lines += [f"**Qualified challenger.** [{result['selected']} package](../results/{JOB}/{name})", ""]
        else:
            lines += ["**Submitted Fogitos v7 remains the strength checkpoint.** " + result["status"] + ".", ""]
        lines += ["[Independent audit of packages, scores, startup slots and game clocks](../results/" + JOB + "/independent-local-audit.json)", ""]
    elif not terminal:
        lines += ["Submitted Fogitos v7 is the strength checkpoint while the comparison runs.", ""]
    else:
        lines += ["The remote run ended before it produced a final result. Submitted Fogitos v7 is the strength checkpoint.", ""]
    lines += ["[Playable learned research build](../" + str(ARCHIVE.relative_to(ROOT)) + ") · [Study design, earlier results and infrastructure failures](v7-group-scheduler-overnight.md)", ""]
    write_report(lines)


def write_report(lines):
    temp = REPORT.with_suffix(".md.tmp")
    temp.write_text("\n".join(lines))
    temp.replace(REPORT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true", help="Follow this one detached job until terminal")
    args = parser.parse_args()
    while True:
        # The transport checks the existing control socket and uses batch mode. No login retries.
        status = json.loads(remote("status"))
        job = next(j for j in status["jobs"] if j["id"] == JOB)
        remote("fetch", "--fetch-study", JOB)
        checked = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        snapshot(job["status"], checked)
        print(checked, job["status"], str(REPORT), flush=True)
        if not args.watch or job["status"] not in ("running", "queued"):
            return
        time.sleep(300)


if __name__ == "__main__":
    main()
