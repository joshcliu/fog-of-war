"""Wait for the frozen clock trial, then use its audited match harness in an isolated run directory."""
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import zipfile

from analyze import ARMS, self_test, summarize

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE/"protocol.json").read_text())
PARENT = HERE.parent/PLAN["predecessor"]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n")
    temp.replace(path)


def wait_for_parent():
    for name, digest in PLAN["dependencies"].items():
        if sha(PARENT/name) != digest:
            raise ValueError(("Changed predecessor harness", name))
    for name, digest in read(HERE/"inputs.json").items():
        if sha(HERE/name) != digest:
            raise ValueError(("Changed follow-up input", name))
    self_test()
    while True:
        for error in (PARENT/"error.json", PARENT/"capacity/error.json"):
            if error.exists():
                raise RuntimeError(("Predecessor stopped for review", read(error)))
        progress = read(PARENT/"progress.json")
        if progress["stage"] == "complete":
            if progress["games"] != 2000 or not (PARENT/"decision.json").is_file():
                raise ValueError("Missing fixed-sample decision")
            rows = [json.loads(line) for line in (PARENT/"field/verified.jsonl").read_text().splitlines()]
            previous = read(PARENT/"protocol.json")
            schedule = {(op,arm,p,c) for op,s in previous["panels"].items() for arm in s["arms"]
                        for p in range(s["pairs"]) for c in ("white","black")}
            if (len(rows) != 2000 or {(r["panel"],r["arm"],r["pair"],r["color"]) for r in rows} != schedule
                    or any(r["failedSide"] is not None or r["infra"] for r in rows)):
                raise ValueError("Predecessor ledger failed integrity check")
            write(HERE/"dependency.json", dict(games=len(rows), decision=read(PARENT/"decision.json")["decision"],
                  ledgerSHA256=sha(PARENT/"field/verified.jsonl")))
            return
        if progress.get("errors"):
            raise RuntimeError(("Errors in predecessor", progress["errors"]))
        supervisor = Path("/proc")/str(read(PARENT/"capacity/started.json")["pid"])
        if (supervisor/"cwd").resolve() != PARENT/"capacity" or b"capacity.py" not in (supervisor/"cmdline").read_bytes():
            if read(PARENT/"progress.json")["stage"] == "complete":
                continue
            raise RuntimeError("Predecessor ended without a verified decision")
        write(HERE/"progress.json", dict(stage="waiting for clock validation", active=0, lanes=[],
              completed=0, parentCompleted=progress.get("completed"), parentTotal=2000))
        time.sleep(30)


def diagnostics(stage, item):
    op,arm,p,c = item
    path = HERE/stage/op/"metrics"/f"{arm}-{p:03d}-{c}.candidate.jsonl"
    turns = [json.loads(line) for line in path.read_text().splitlines()]
    ordinary = [t for t in turns if t.get("decisionSource") == "search" and t.get("iterations",0) > 0]
    loop = sum(t["loopSeconds"] for t in ordinary)
    if not ordinary or loop <= 0:
        raise ValueError(("Missing ordinary search metrics", item))
    measures = {out:sum(t[key] for t in ordinary)/loop for out,key in
                (("iterationsPerSecond","iterations"), ("expansionsPerSecond","loopExpansions"),
                 ("waitFraction","solverPauseSeconds"))}
    if not all(math.isfinite(v) and v >= 0 for v in measures.values()) or sum(t["solverPassSeconds"] for t in ordinary) <= 0:
        raise ValueError(("Invalid search accounting",item))
    return dict(**measures, ordinarySearches=len(ordinary), metricsSHA256=sha(path))


def observe_worker(pid, arm, found, errors):
    """Both opponents have separate executables, so this identifies the RC13 seat."""
    from run import PACKAGE
    brain = PACKAGE/"bin/brain"
    try:
        while Path(f"/proc/{pid}").is_dir() and arm not in found:
            stack = [pid]
            seen = set()
            while stack:
                child = stack.pop()
                if child in seen:
                    continue
                seen.add(child)
                proc = Path("/proc")/str(child)
                try:
                    if (proc/"exe").resolve(strict=True) == brain:
                        expected = PLAN["arms"][arm]
                        values = dict(part.split(b"=",1) for part in (proc/"environ").read_bytes().split(b"\0") if b"=" in part)
                        observed = {k:values.get(k.encode(),b"").decode() for k in expected}
                        if observed != expected:
                            raise ValueError(("Native settings disagree",arm,observed))
                        found[arm] = observed
                        return
                    for children in (proc/"task").glob("*/children"):
                        stack.extend(map(int, children.read_text().split()))
                except (FileNotFoundError,ProcessLookupError):
                    continue
            time.sleep(.5)
    except Exception as exc:
        errors.append(repr(exc))


def main():
    with (HERE/"started.json").open("x") as out:
        json.dump(dict(pid=os.getpid(), utc=datetime.datetime.now(datetime.timezone.utc).isoformat()),out)
    if HERE.name != PLAN["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Invalid study directory or inherited player configuration")
    wait_for_parent()
    sys.path.insert(0,str(PARENT))
    import run as trial
    sys.path.insert(0,str(PARENT/"capacity"))
    from capacity import available
    trial.HERE = HERE
    trial.PLAN = PLAN
    trial.NAMES = {op:op for op in PLAN["opponentHashes"]}
    trial.acquire = available
    trial.check_seeds()
    trial.DEFAULTS["direct"] = trial.defaults(trial.PACKAGE)
    archive = trial.RELEASE/"fogitos-v11-rc13-castling-fix.zip"
    full = read(trial.RELEASE/"full-check.json")
    if not full["passed"] or sha(archive) != full["sha256"] or full["sha256"] != PLAN["candidateSHA256"]:
        raise ValueError("Frozen RC13 archive mismatch")
    with zipfile.ZipFile(archive) as z:
        if z.read("SHA256SUMS") != (trial.PACKAGE/"SHA256SUMS").read_bytes():
            raise ValueError("RC13 manifest mismatch")
    subprocess.run(["sha256sum","--quiet","-c","SHA256SUMS"],cwd=trial.PACKAGE,check=True)
    if not PLAN["arms"]["stock"].items() <= trial.DEFAULTS["direct"].items():
        raise ValueError("Ordinary arm differs from the release")
    for name, expected in trial.HARNESS.items():
        if sha(trial.ARENA/"src"/name) != expected:
            raise ValueError(("Harness mismatch",name))
    for op, digest in PLAN["opponentHashes"].items():
        pkg = trial.opponent_path(op)
        trial.verify(pkg,digest)
        trial.DEFAULTS[op] = trial.defaults(pkg)
        dst = HERE/"runners"/op
        dst.mkdir(parents=True)
        source = (trial.ARENA/"src/runner.py").read_text()
        if source.count("else 'v7'") != 2:
            raise ValueError("Unknown runner")
        (dst/"runner.py").write_text(source.replace("else 'v7'", "else "+repr(op)))
        shutil.copyfile(trial.ARENA/"src/referee.py",dst/"referee.py")
    original_schedule = trial.schedule

    def schedule(specs):
        queue = original_schedule(specs)
        order = list(ARMS)
        result = type(queue)()
        for _ in range(0,len(queue),len(order)):
            group = [queue.popleft() for _ in order]
            op,_,p,c = group[0]
            if {(entry[0],entry[2],entry[3]) for entry in group} != {(op,p,c)} or {entry[1] for entry in group} != set(order):
                raise ValueError("Arms are not grouped at one seed and color")
            offset = (p+(2 if c=="black" else 0)) % len(order)
            result.extend((op,a,p,c) for a in order[offset:]+order[:offset])
        return result

    trial.schedule = schedule
    original_validate = trial.validate
    def validate(stage,item,specs,lane):
        return dict(**original_validate(stage,item,specs,lane), **diagnostics(stage,item))

    original_launch = trial.launch
    threads,found,errors = [],{},[]
    def launch(slot,stage,item,specs):
        proc = original_launch(slot,stage,item,specs)
        if stage == "safety":
            watcher = threading.Thread(target=observe_worker,args=(proc.pid,item[1],found,errors),daemon=True)
            threads.append(watcher)
            watcher.start()
        return proc

    trial.launch, trial.validate = launch, validate
    leases = []
    try:
        safety = trial.play("safety", PLAN["safety"], leases)
        for watcher in threads:
            watcher.join(timeout=3)
        if (errors or set(found) != set(ARMS) or len(safety) != 16 or
                any(not any(r["arm"] == arm and r["expansionsPerSecond"] > 0 for r in safety) for arm in ARMS)):
            raise ValueError(("Safety diagnostic failed",found,errors))
        write(HERE/"safety.json",dict(games=len(safety),passed=True,settings=found))
        rows = trial.play("field", PLAN["panels"], leases)
        result = summarize(rows, PLAN)
        write(HERE/"decision.json",result)
        write(HERE/"progress.json",dict(stage="complete",games=len(rows),decision=result["decision"]))
    finally:
        for _,handles in leases:
            for h in handles:
                h.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        write(HERE/"error.json",dict(error=repr(exc)))
        raise
