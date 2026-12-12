"""Qualify the actual RC4 archive and measure both seats against submitted v7."""
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_color_sighting import study as baseline
from benchmarks.v8_wide_checkpoint import package

base, field, grid = baseline.base, baseline.field, baseline.grid


def setup(plan, out):
    scratch = base.paths(plan)
    scratch.mkdir(parents=True, exist_ok=False)
    v7 = scratch / base.v7.NAME
    assert base.v7.build(v7) == plan["release"]
    rc4 = out / package.NAME
    assert package.build(v7, rc4) == plan["candidateSha"]
    for name, archive in (("v7",v7), ("combined",rc4)):
        dest = scratch / name
        with ZipFile(archive) as z:
            z.extractall(dest)
        subprocess.run(["bash",dest/"build.sh"], check=True, stdout=subprocess.DEVNULL, cwd=scratch)
    installed = scratch / "combined"
    python = ROOT / plan["modelPython"]
    reference = base.scorer_env(ROOT, python)
    reference["FOW_PRIOR_MODEL"] = str(ROOT/plan["frozenExperiment"]/"model")
    packed = base.scorer_env(installed, python)
    checks = {}
    for seat in field.SIDES:
        assert base.check_scores("archive",packed,seat,scratch) == base.check_scores("source",reference,seat,scratch)
        env = dict(reference, FOGITOS_EXACT_BELIEF="1", FOGITOS_FRESH_DEPTH_AUDIT="1",
                   FOGITOS_TARGET_256="1", FOGITOS_ADD_128="0", FOGITOS_FRESH_GROWTH="joint",
                   FOGITOS_WIDE_WHITE_SIGHTING=str(int(seat=="white")))
        checks[seat] = base.check_native(seat, [
            (package.WORKERS[seat], ROOT/plan["stockfish"], env),
            (installed/"bin/brain", installed/"bin/stockfish14", packed)])
    field.save(out/"archive-checks.json", dict(archive=plan["candidateSha"], parent=plan["release"], seats=checks))


def play(plan, dest):
    grid.ready(plan, dest)
    with patch.object(field, "command", baseline.command):
        field.play(plan, dest)
    row = field.read(dest/"audited.json")
    work = Counter()
    for seat in field.SIDES:
        experimental = row["arm"] == "candidate" and row["color"] == seat
        sight = experimental and seat == "white"
        log = dest/(seat+".jsonl.gz")
        if not log.exists():
            assert row["forfeit"]
            continue
        with gzip.open(log,"rt") as f:
            for turn in map(json.loads,f):
                if turn["decisionSource"] != "search":
                    if row["color"] == seat and turn["decisionSource"] != "prefix":
                        work["fallbackTurns"] += 1
                    continue
                assert turn["tacticalEnabled"] and bool(turn.get("combinedBelief")) == experimental
                assert ("rootTarget" in turn) == experimental and ("sightCalls" in turn) == sight
                if experimental:
                    assert (turn["rootTarget"],turn["extraRootBudget"],turn["growthMode"]) == (256,0,"joint")
                if row["color"] == seat:
                    work["searches"] += 1
                    for k in ("sightDirected","iterations","expansions","growthNodes","freshWorlds","beliefSeconds"):
                        work[k] += turn.get(k,0)
    row["work"] = dict(work)
    field.save(dest/"audited.json", row)
    if row["forfeit"] and (row["plies"] == 0 or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"),row)


def run(plan, path):
    assert plan["opponents"]==["v7"] and plan["clock"]==[180,2]
    for name, expected in (plan["hashes"] | plan["remoteHashes"]).items():
        if grid.engine.digest(ROOT/name) != expected:
            raise ValueError("Changed input " + name)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    field.save(out/"protocol.json", plan)
    setup(plan, out)
    lanes = base.setup_lanes(plan, out, path)
    (out/"slots").mkdir()
    (out/"slots"/"0").touch()
    (out/"startup-failures").mkdir()
    report = dict(candidateSha=plan["candidateSha"],ready=False)
    for stage in ("smoke","direct","repeat"):
        specs = list(base.specs(plan, stage))
        expected = {s["id"]:s for s in specs}
        assert len(expected)==len(specs)==(4 if stage=="smoke" else 400)
        with patch.object(field.jobs,"__file__",__file__):
            rows = field.jobs.execute(plan,path,stage,specs,lanes)
        assert {r["id"] for r in rows} == expected.keys() and len(rows)==len(expected)
        assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
        scores,pairs = base.scores(plan,rows)
        c = scores["candidate-v7"]
        work = {seat:Counter() for seat in field.SIDES}
        for r in rows:
            if r["arm"]=="candidate":
                work[r["color"]].update(r["work"])
        used = work["white"]["sightDirected"]>0 and all(w["growthNodes"]>0 for w in work.values())
        passed = used and not any(r["forfeit"] for r in rows)
        summary = dict(scores=scores,workByColor=work)
        if stage!="smoke":
            diff = baseline.compare(plan,rows,pairs)
            summary["matchedDifference"] = diff
            passed = passed and c["points"]>=120 and c["score95"][0]>.5 and diff["both"]["change"]>0
        summary["passed"] = passed
        report[stage] = summary
        field.save(out/(stage+"-summary.json"),summary)
        field.save(out/"progress.json",report)
        if not passed:
            report["stopped"] = stage
            break
    field.save(out/"startup-audit.json",grid.audit_starts(sorted(out.glob("*/*/startup.jsonl")),1))
    assert grid.engine.digest(out/package.NAME)==plan["candidateSha"]
    report["ready"] = report.get("repeat",{}).get("passed",False)
    field.save(out/"result.json",report)


if __name__=="__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    limited = field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda cls,d,n,log:limited(cls,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]):
                run(plan,path)
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=2:
                raise RuntimeError("Repeated startup failures")
            play(plan,Path(sys.argv[2]))
