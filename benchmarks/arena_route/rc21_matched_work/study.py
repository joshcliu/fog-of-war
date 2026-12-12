"""Run the sealed RC21 diagnostic under leased Sketch5 four-CPU lanes."""
from collections import deque
import json
import os
from pathlib import Path
import random
import runpy
import subprocess
import sys
import time

from comparison import COLORS, FAMILIES, admission, sha256
from runtime import BASE, adopt_build

HERE = Path(__file__).resolve().parent
BUILD = HERE / "lab-build"
PLAN = json.loads((HERE / "protocol.json").read_text())
AUDIT = HERE.parent / PLAN["stockAudit"]
grader = runpy.run_path(str(HERE / "grade.py"), run_name="rc21_matched_grade")
final, verify_origin = grader["final"], grader["verify_origin"]
sys.path.insert(0, str(BASE / "runs/rc13-clock-validation-20261130-v1/capacity"))
from capacity import available, trial


def atomic(name, obj):
    temp = HERE / (name + ".writing")
    with temp.open("x") as handle:
        json.dump(obj, handle, indent=2, sort_keys=True)
    temp.replace(HERE / name)


def launch(slot, label, args):
    lane, handles = slot
    with (HERE / "logs" / (label + ".log")).open("x") as stream:
        return subprocess.Popen(["taskset", "-c", ",".join(map(str, lane)), "prlimit", "--as=8589934592",
            "--", "timeout", "--kill-after=8s", "12h", str(trial.PY), "-Bu", HERE / "lab.py",
            "--audit", AUDIT, "--build", BUILD, *map(str, args)], cwd=HERE, stdout=stream, stderr=subprocess.STDOUT,
            pass_fds=tuple(h.fileno() for h in handles))


def may_allocate(wanted, occupied):
    # The native limit is 8 GiB per process. Allow 8 GiB additional headroom per
    # newly enrolled pair on top of the older free-lane allocator's reserve.
    free_kib = int(next(x.split()[1] for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")))
    count = min(wanted, max(0, (free_kib - 16*1024**2)//(8*1024**2)))
    return available(count, occupied) if count > 0 else []


def main():
    if (HERE / "started.json").exists() or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Already started or inherited an unsealed bot setting")
    manifest = json.loads((HERE / "manifest.json").read_text())
    for name, digest in manifest.items():
        if sha256(HERE / name) != digest:
            raise ValueError(("Changed staged file", name))
    gate = admission(AUDIT)
    if gate != PLAN["auditDecisionSHA256"] or sha256(AUDIT / "field/verified.jsonl") != PLAN["auditLedgerSHA256"]:
        raise ValueError("Stock gate fingerprint differs")
    (HERE / "logs").mkdir()
    atomic("started.json", {"pid": os.getpid(), "at": time.time(), "protocolSHA256": manifest["protocol.json"]})
    slots = []
    active = {}
    try:
        while not slots:
            atomic("progress.json", dict(stage="waiting for qualification lane", at=time.time()))
            slots = may_allocate(1, [])
            if not slots:
                time.sleep(20)
        installer = "rc21_candidate/install.py"
        adopt_build(BUILD, HERE.parent / PLAN["reuseCleanBuild"], manifest[installer], gate)
        stages = []
        for step in ("qualify", "qualify-work"):
            for color in COLORS:
                stages.append((step + "-" + color, [step, "--color", color]))
        for name, cmd in stages:
            atomic("progress.json", dict(stage=name, games=0, lanes=[slots[0][0]], at=time.time()))
            if launch(slots[0], name, cmd).wait() != 0:
                raise RuntimeError(("Qualification failed", name))
        order = [(pair, color) for pair in range(FAMILIES) for color in COLORS]
        random.Random(212105).shuffle(order)
        waiting = deque(order)
        rows, errors = [], []
        next_allocation = 0.
        while waiting or active:
            for i, (proc, pair, color) in list(active.items()):
                if proc.poll() is None:
                    continue
                del active[i]
                try:
                    if proc.returncode:
                        raise RuntimeError(("Worker exit", proc.returncode))
                    result = verify_origin(BUILD, pair, color, gate)
                    with (HERE / "closed.jsonl").open("a") as f:
                        print(json.dumps(result, separators=(",", ":")),file=f,flush=True)
                    rows.append(result)
                except Exception as exc:
                    errors.append([pair, color, repr(exc)])
                    waiting.clear()
            if waiting and time.monotonic() >= next_allocation and len(slots)<PLAN["maxLanes"]:
                slots.extend(may_allocate(min(len(waiting), PLAN["maxLanes"] - len(slots)),
                                          [cpu for lane, _ in slots for cpu in lane]))
                next_allocation = time.monotonic() + 40
            for i, slot in enumerate(slots):
                if i in active or not waiting:
                    continue
                pair, color = waiting.popleft()
                label = f"origin-{pair:02d}-{color}"
                active[i] = launch(slot, label, ["origin", "--pair", pair, "--color", color]), pair, color
            atomic("progress.json", dict(stage="draining after error" if errors else "prospective forks",
                at=time.time(), games=len(rows), changed=sum(r["changed"] for r in rows), active=len(active),
                queued=len(waiting), errors=errors, lanes=[lane for lane,_ in slots]))
            if waiting or active:
                time.sleep(10)
        if errors:
            raise RuntimeError(("Retained failed origins",errors))
        decision = final(rows)
        decision.update(ledgerSHA256=sha256(HERE / "closed.jsonl"), buildSHA256=sha256(BUILD / "build.json"),
                        protocolSHA256=sha256(HERE / "protocol.json"), auditDecisionSHA256=gate)
        atomic("decision.json",decision)
        atomic("progress.json", dict(stage="complete",games=len(rows),passed=decision["passed"],at=time.time()))
    finally:
        for _, handles in slots:
            for handle in handles:
                handle.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        atomic("error.json", dict(error=repr(exc), at=time.time()))
        raise
