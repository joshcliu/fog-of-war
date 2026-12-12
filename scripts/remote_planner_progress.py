"""Read live branch counts for a registered planner study over the existing SSH socket."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys


def snapshot(root, identity):
    folder = root / "results" / identity
    state = json.loads((root / "results/remote-jobs" / identity / "state.json").read_text())
    protocol = root / "benchmarks/plans" / (identity + ".json")
    plan = json.loads(protocol.read_text())
    assert plan["id"] == state["id"] == identity
    pid = state["pid"]
    worker = root / "scripts/learning/planner_returns_worker.py"
    expected = [str(worker), "worker", identity, "--plan", str(protocol)]
    try:
        proc = Path("/proc") / str(pid)
        live = proc.stat().st_uid == os.getuid() and (
            proc.joinpath("cmdline").read_bytes().decode().strip("\0").split("\0")[1:] == expected)
    except (FileNotFoundError, ProcessLookupError):
        live = False
    progress = folder / "progress.jsonl"
    rows = [] if not progress.exists() else [
        json.loads(line) for line in progress.read_text().splitlines(keepends=True) if line.endswith("\n")]
    hardware = folder / "hardware.json"
    assert len({r["index"] for r in rows}) == len(rows)
    return dict(id=identity, state=state["status"], workerPID=pid, verifiedLive=live,
                workers=json.loads(hardware.read_text())["workers"] if hardware.exists() else None,
                admitted=len(list(folder.glob("branch-*/"))), completed=sum(r["ok"] for r in rows),
                failures=sum(not r["ok"] for r in rows), scheduled=len(plan["jobs"]),
                audited=(folder / "review.json").is_file(), started=state["startedAt"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("identity")
    parser.add_argument("--remote-root", type=Path)
    args = parser.parse_args()
    assert args.identity.startswith("sketch5-") and all(c.isalnum() or c == "-" for c in args.identity)
    if args.remote_root:
        print(json.dumps(snapshot(args.remote_root, args.identity)))
    else:
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / ".remote-compute.json").read_text())
        ssh = ["ssh", "-F", config["sshConfig"], "-S", config["controlSocket"],
               "-o", "BatchMode=yes", "-o", "ProxyCommand=false"]
        subprocess.run([*ssh, "-O", "check", config["host"]], timeout=10, check=True)
        cmd = shlex.join(["python3", "-", args.identity, "--remote-root", config["root"]])
        subprocess.run([*ssh, config["host"], cmd], input=Path(__file__).read_bytes(), check=True, timeout=30)
