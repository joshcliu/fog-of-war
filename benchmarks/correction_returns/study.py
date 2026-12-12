"""Score fixed move selectors on independent, color- and seed-matched continuations."""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path
import sys
import tarfile
import hashlib
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.guard_monotonic_games import run as execution
from benchmarks.sketch5_parallel import save as replace
from benchmarks.search_corrections.study import pins, verify


def roster_pins(plan):
    roster = read(ROOT / plan["rosterPlan"])
    archive = ROOT / roster["opponentArchive"]
    assert sha(archive) == roster["opponentArchiveSha256"]
    result = {}
    with tarfile.open(archive) as source:
        for member in source:
            if member.isfile() and member.name.endswith(".py"):
                result[str(Path(roster["opponentCheckout"]) / member.name)] = hashlib.sha256(
                    source.extractfile(member).read()).hexdigest()
    assert result[str(Path(roster["opponentCheckout"])/roster["bots"]["misty-resolve"]["adapter"])] == roster["bots"]["misty-resolve"]["adapterSha256"]
    return result


def compare(plan, rows):
    assert len(rows) == len(plan["jobs"]) and all(r["status"] in ("complete", "censored") for r in rows)
    table = {}
    for r in rows:
        j = r["job"]
        assert j == plan["jobs"][j["index"]]
        key = (j["parent"], j["opponent"], j["repeat"], j["action"])
        assert key not in table
        table[key] = r
    estimates = {}
    for opponent in ("release", "misty-resolve"):
        estimates[opponent] = {}
        for selector in ("teacher", "control", "material"):
            entries = []
            for c in plan["cases"].values():
                diffs = []
                scores = []
                for rep in range(4):
                    branches = [table[c["index"], opponent, rep, a] for a in (0,1)]
                    assert branches[0]["receipt"] == branches[1]["receipt"]
                    assert branches[0]["receipt"][c["side"]] == table[c["index"], "release", rep, 0]["receipt"][c["side"]]
                    for r in branches:
                        outcome = r["result"]
                        assert outcome in ("1-0", "0-1", "1/2-1/2", "*")
                    y = [(.0, 1.) if r["result"]=="*" else (.5, .5) if r["result"]=="1/2-1/2" else
                         (float((r["result"]=="1-0")== (c["side"]=="white")),)*2 for r in branches]
                    pick = c[selector] if selector != "material" else plan["materialChoices"][str(c["index"])][opponent][rep]
                    scores.append(dict(original=y[0], selected=y[int(pick)]))
                    diffs.append((y[1][0]-y[0][1], y[1][1]-y[0][0]) if pick else (0.,0.))
                entries.append(dict(parent=c["index"], diffs=diffs, scores=scores))
            gains=[[sum(e["diffs"][rep][endpoint] for e in entries) for endpoint in (0,1)] for rep in range(4)]
            estimates[opponent][selector]=dict(gainByRepeat=gains, independentLower=gains[2][0]+gains[3][0], parents=entries)
    return dict(eligibleParents=len(plan["cases"]), branches=len(rows), statuses=dict(Counter(r["status"] for r in rows)),
                unchangedIneligible=48-len(plan["cases"]), estimates=estimates,
                admitFitting=all(v["teacher"]["independentLower"]>0 for v in estimates.values()),
                isFullGameStrengthTest=False)


def material_choices(plan, rows, out):
    # Estimation repeats 0/1 choose moves to score independently on repeats 2/3 and vice versa.
    # This is a retrospective analysis using referee material and is never sent to an actor.
    from benchmarks.correction_returns.branch import position
    from benchmarks.private_reply_value.probe import material
    values = {}
    for r in rows:
        j = r["job"]
        case=plan["cases"][str(j["parent"])]
        board, _, _, _ = position(plan, case)
        file = out / f"branch-{j['index']:04d}" / "moves.jsonl"
        with file.open() as stream:
            for i, line in enumerate(stream):
                if i==6: break
                board.push_uci(json.loads(line)["move"])
        own=case["side"]=="white"
        if r["status"]=="complete" and r["plies"]<=6:
            value = 0 if r["result"]=="1/2-1/2" else 100 if (r["result"]=="1-0")==own else -100
        else:
            value = material(board, own)
        values[j["parent"],j["opponent"],j["repeat"],j["action"]]=value
    return {str(c["index"]):{s:[values[c["index"],s,rep^2,1] > values[c["index"],s,rep^2,0] for rep in range(4)]
                             for s in ("release","misty-resolve")} for c in plan["cases"].values()}


def main(path):
    plan=read(path)
    assert len(plan["jobs"])==16*len(plan["cases"])
    out=ROOT / plan["output"]
    with compute_slot(plan["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        hashes=pins(plan)
        hashes.update(roster_pins(plan))
        verify(hashes)
        save(out/"pins.json",hashes)
        hw=hardware(plan)
        save(out/"hardware.json", hw)
        execution.LANES=hw["lanes"]
        slots=out/"startup-slots"
        slots.mkdir()
        for i in range(2): (slots/str(i)).touch(exist_ok=False)
        from benchmarks.correction_returns.branch import qualify_resolve
        preflight=out/"parity"
        preflight.mkdir()
        affinity=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0])
            qualify_resolve(plan,preflight,slots)
        finally:
            os.sched_setaffinity(0,affinity)
        lock=threading.Lock()
        jobs=iter(plan["jobs"])
        stop=threading.Event()
        rows=[]

        def lane(i):
            while True:
                with lock:
                    job=None if stop.is_set() else next(jobs,None)
                if job is None: return
                directory=out/f"branch-{job['index']:04d}"
                directory.mkdir(exist_ok=False)
                try:
                    command=[str(ROOT/plan["python"]), "-B", str(ROOT/"benchmarks/correction_returns/branch.py"),
                             str(path),str(job["index"])]
                    stats=execution.run_logged(command,directory/"execution",i,timeout=plan["branchWallSeconds"],slot_fd=fd)
                    if stats["returncode"]!=0: raise RuntimeError(f"branch exited {stats['returncode']}")
                    row=read(directory/"result.json")
                except Exception as exc:
                    stop.set()
                    row=dict(status="failed",error=repr(exc),job=job)
                    save(directory/"failure.json",row)
                with lock:
                    rows.append(row)
                    replace(out/"progress.json",dict(finished=len(rows),statuses=dict(Counter(r["status"] for r in rows))))

        with ThreadPoolExecutor(hw["workers"]) as pool:
            list(pool.map(lane,range(hw["workers"])))
        verify(hashes)
        rows.sort(key=lambda r:r["job"]["index"])
        save(out/"rows.json",rows)
        assert not stop.is_set() and len(rows)==len(plan["jobs"]), "Retain failed branch and siblings; stop for review"
        plan["materialChoices"]=material_choices(plan,rows,out)
        save(out/"material.json",plan["materialChoices"])
        save(out/"comparison.json",compare(plan,rows))


if __name__ == "__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True)
    main(ap.parse_args().plan.resolve())
