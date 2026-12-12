"""Read Sketch5 match ledgers for the local viewer, using the existing SSH master."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
CARRY = "sketch5-v8-opening-reply-carry-2026-11-26-v3"
CENSUS = "sketch5-v8-uncapped-opening-eight-2026-11-26-v1"
STUDIES = {
    CENSUS: ("Eight-move opening census", "Expand every retained board through own move eight and match the control’s opening time.", "All compatible boards", "Time-matched 256"),
    CARRY: ("Opening reply carry", "Prepare replies through own move ten within a four-second opening budget.", "Prepared replies", "Ordinary 256"),
}
STAGES = ("match", "coverage", "matched")
MODES = ("prepared", "ordinary")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def score(folder):
    """Only newline-committed rows are eligible. Refusals and failures stay visible."""
    arms = {mode: Counter() for mode in MODES}
    pairs = {}
    ids = set()
    errors = 0
    stamp = None
    for stage in STAGES:
        path = folder / (stage + "-closed.jsonl")
        if not path.is_file():
            continue
        stamp = max(stamp or 0, path.stat().st_mtime)
        with path.open("rb") as stream:
            for line in stream:
                if not line.endswith(b"\n"):
                    break
                item = json.loads(line)
                if not item["ok"]:
                    errors += 1
                    continue
                row = item["row"]
                identity, mode, points = row["id"], row["mode"], row["points"]
                if identity in ids or points not in (0, .5, 1) or row["color"] not in ("white", "black"):
                    raise ValueError("Invalid or duplicate scored game")
                ids.add(identity)
                arm = arms[mode]
                arm["games"] += 1
                arm["points"] += points
                arm[{0: "losses", .5: "draws", 1: "wins"}[points]] += 1
                arm["forfeits"] += bool(row["forfeit"])
                arm["ownForfeits"] += row["forfeit"] == row["color"]
                audit = row.get("openingAudit", {})
                for key in ("opportunities", "responseHit", "above512", "completeUpdates", "openingTurns", "clockSeconds"):
                    arm[key] += audit.get(key, 0)
                pair = pairs.setdefault((row["seed"], row["color"]), {})
                if mode in pair:
                    raise ValueError("Duplicate opening and seat")
                pair[mode] = points
    matched = [p["prepared"] - p["ordinary"] for p in pairs.values() if len(p) == 2]
    return dict(arms=arms, games=len(ids), errors=errors, pairs=len(matched), pairedPoints=sum(matched),
                ledgerAt=datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp else None)


def local_queue(results, job):
    row = read_json(results / "local-dispatch" / job / "state.json", {}) or {}
    return {k: row.get(k) for k in ("status", "predecessor", "checkedAt")}


def remote_scores(root, relevant):
    # Status and worker ownership come from the repository's canonical read-only client.
    proc = subprocess.run([sys.executable, HERE / "remote_compute.py", "status"], cwd=root,
                          capture_output=True, timeout=20, check=True)
    status = json.loads(proc.stdout)
    registered = {r["id"] for r in status["jobs"]}
    wanted = [job for job in relevant if job in registered]
    result = {}
    if wanted:
        # Stream just the scoreboard reader over the same authenticated master. No deployment
        # and no replay transfers. The IDs are server-side constants, never HTTP parameters.
        cfg = read_json(root / ".remote-compute.json")
        argv = ["ssh", "-F", cfg["sshConfig"], "-S", cfg["controlSocket"], "-o", "BatchMode=yes",
                "-o", "ProxyCommand=false", cfg["host"],
                shlex.join(["python3", "-", "--scores", cfg["root"], *wanted])]
        proc = subprocess.run(argv, input=Path(__file__).read_bytes(), capture_output=True, timeout=20, check=True)
        result = json.loads(proc.stdout)
    return status, result


def summarize_status(status):
    return {r["id"]: {k: r.get(k) for k in ("id", "status", "startedAt", "completedAt")}
            for r in status.get("jobs", []) if r.get("id")}


class LiveRuns:
    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()
        self.busy = False
        self.next_check = 0.
        self.online = False
        self.snapshot = None
        self.message = ""
        self.cache = root / "results" / "viewer-live-scores.json"

    def update(self):
        try:
            remote, scores = remote_scores(self.root, STUDIES)
            snapshot = dict(checkedAt=remote["checkedAt"], jobs=summarize_status(remote), scores=scores)
            temp = self.cache.with_suffix(".tmp-" + str(id(self)))
            temp.write_text(json.dumps(snapshot))
            temp.replace(self.cache)
            with self.lock:
                self.snapshot = snapshot
                self.online = True
                self.message = ""
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            with self.lock:
                self.online = False
                self.message = "Sketch5 refresh unavailable. Showing the last saved results."
        finally:
            with self.lock:
                self.busy = False
                self.next_check = time.monotonic() + 25

    def report(self):
        results = self.root / "results"
        with self.lock:
            if self.snapshot is None:
                self.snapshot = read_json(self.cache, {}) or {}
            if not self.busy and time.monotonic() >= self.next_check and (self.root / ".remote-compute.json").is_file():
                self.busy = True
                threading.Thread(target=self.update, daemon=True).start()
            snap = self.snapshot
            busy, online, message = self.busy, self.online, self.message
        jobs = snap.get("jobs", {})
        checked = snap.get("checkedAt")
        if not jobs:
            status = read_json(results / "remote-status.json", {}) or {}
            jobs, checked = summarize_status(status), status.get("checkedAt")
        cards = []
        for job, (title, desc, candidate, control) in STUDIES.items():
            state = jobs.get(job, {})
            queue = local_queue(results, job)
            current = state.get("status") or queue["status"] or "Unverified"
            saved = snap.get("scores", {}).get(job)
            if saved is None:
                saved = score(results / job)
            plan = read_json(self.root / "benchmarks" / "plans" / (job + ".json"), {})
            target = len(plan.get("openings", [])) * 2 or None
            cards.append(dict(id=job, title=title, description=desc, labels=dict(prepared=candidate, ordinary=control),
                              state=current, queuedAfter=queue["predecessor"] if not state else None,
                              target=target, **saved))
        order = lambda c: (0 if c["state"] == "running" else 1 if "queued" in c["state"] else 2)
        recent = sorted(jobs.values(), key=lambda r: r["startedAt"] or "", reverse=True)[:15]
        return dict(studies=sorted(cards, key=order), recent=recent, checkedAt=checked,
                    online=online, refreshing=busy, message=message)


if __name__ == "__main__":
    if len(sys.argv) < 4 or sys.argv[1] != "--scores" or not all(job in STUDIES for job in sys.argv[3:]):
        raise SystemExit("Expected a known match study")
    folder = Path(sys.argv[2]) / "results"
    print(json.dumps({job: score(folder / job) for job in sys.argv[3:]}))
