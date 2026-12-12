"""Withdraw one owned Sketch5 worker only while it is waiting on the source lock."""
import json
import os
from pathlib import Path
import signal
import sys
import time
from datetime import datetime, timezone

root = Path(sys.argv[1]).resolve()
job = sys.argv[2]
folder = root / "results/remote-jobs" / job
state_path = folder / "state.json"
state = json.loads(state_path.read_bytes())
if state["id"] != job or state["status"] != "queued":
    raise SystemExit("Only a queued job can be withdrawn")
pid = state["pid"]
proc = Path("/proc") / str(pid)
fd = os.pidfd_open(pid)
if proc.stat().st_uid != os.getuid():
    raise SystemExit("Different process owner")
argv = (proc / "cmdline").read_bytes().split(b"\0")
expected = [os.fsencode(root / "scripts/remote_worker.py"), b"worker", job.encode()]
if argv[1:4] != expected:
    raise SystemExit("Job worker identity mismatch")
# Stop this exact PID briefly so that the waiting worker cannot win the lock
# between the state check and cancellation. Resume if it already started work.
signal.pidfd_send_signal(fd, signal.SIGSTOP)
cancelled = False
try:
    for _ in range(100):
        if (proc / "stat").read_text().rsplit(")", 1)[1].strip().split()[0] == "T":
            break
        time.sleep(.02)
    else:
        raise RuntimeError("Worker did not pause")
    children = (proc / "task" / str(pid) / "children").read_text().strip()
    current = json.loads(state_path.read_bytes())
    if (current != state or children or (root/"results"/job).exists()
            or (folder/"protocol.json").exists()):
        raise RuntimeError("Job started or owns output; leaving it running")
    # A queued worker has not launched its command or retained a compute slot.
    signal.pidfd_send_signal(fd, signal.SIGKILL)
    cancelled = True
    when = datetime.now(timezone.utc).isoformat()
    receipt = dict(id=job, status="cancelled before start", checkedAt=when, pid=pid, gamesStarted=0)
    with (folder/"cancelled-before-start.json").open("x") as output:
        json.dump(receipt, output)
    scratch = folder/"cancelled-state.tmp"
    with scratch.open("x") as output:
        json.dump(dict(current, status=receipt["status"], completedAt=when), output)
    scratch.replace(state_path)
    print(json.dumps(receipt))
finally:
    if not cancelled:
        signal.pidfd_send_signal(fd, signal.SIGCONT)
    os.close(fd)
