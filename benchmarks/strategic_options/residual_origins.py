"""Collect compatible root boards after frozen v5 has committed its move."""
import argparse
from collections import Counter
from copy import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import read, save, sha, unpack

HERE = Path(__file__).parent
ARCHIVE = "fogitos-v5-private-sampler.zip"
ADAPTER = "benchmarks/misty_deadline_contract/adapter.py"
NAME = "Fogitos v5 private board sampler RC1"


def compose(plan, archive):
    parent = ROOT / plan["archives"]["release"]
    with ZipFile(parent) as old, ZipFile(archive, "x") as new:
        manifest = index(old)
        adapter = replace(old.read(ADAPTER).decode(), "        self.own=chosen", """        from capture_residual import capture
        evidence = capture(self.enum, row, final)
        if evidence is not None:
            row["residualSample"] = evidence
            row["decisionSeconds"] = time.monotonic()-start
        self.own=chosen""")
        changes = {ADAPTER: adapter.encode(), "capture_residual.py": (HERE/"capture_residual.py").read_bytes(),
                   "launch.py": replace(old.read("launch.py").decode(), plan["labels"]["release"], NAME).encode()}
        for name, data in changes.items():
            compile(data, name, "exec")
            manifest["files"][name] = dict(sha256=sha256(data).hexdigest(), bytes=len(data))
        manifest.update(candidate=NAME, baseArchiveSha256=sha(parent), experimental=True, arenaValidated=False)
        changes["package-manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode()
        for entry in old.infolist():
            new.writestr(copy(entry), changes.get(entry.filename, old.read(entry)))
        entry = copy(old.getinfo("thp_policy.py"))
        entry.filename = "capture_residual.py"
        new.writestr(entry, changes[entry.filename])
    with ZipFile(archive) as z:
        assert z.testzip() is None and index(z) == manifest
    return sha(archive)


def build(plan, out):
    archive = out / ARCHIVE
    digest = compose(plan, archive)
    unpack(archive, out/"observer/package", digest)
    wires = {}
    for arm in ("release", "observer"):
        trace = out / (arm+"-wire.jsonl")
        wire(ROOT / plan["python"], out/arm/"package", trace, plan["wireSeed"])
        row, = map(json.loads, trace.read_text().splitlines())
        assert "residualSample" not in row
        wires[arm] = {k: row[k] for k in ("move","source","roots","digest")}
    assert wires["observer"] == wires["release"]
    receipt = dict(archive=digest, wire=wires)
    save(out/"qualification.json", receipt)
    return receipt


def activation(rows, arm):
    counts = Counter()
    for row in rows:
        counts["decisions"] += 1
        sample = row.get("residualSample")
        if sample is None:
            continue
        assert arm == "observer"
        counts[sample["reason"]] += 1
        if sample["reason"] == "sampled":
            assert (sample["digest"], sample["endpoint"], sample["generation"]) == (
                row["digest"], row["endpoint"], row["snapshot"]["generation"])
            assert len(set(row["roots"] + sample["extra"])) == 128
            assert row["move"] == sample["native"] and sample["alternative"] != row["move"]
    return dict(counts)


def summarize(plan, rows):
    assert len(rows) == len(plan["games"]) == 100
    out = ROOT / plan["output"]
    samples, points = Counter(), Counter()
    cells = Counter()
    for spec in plan["games"]:
        folder = out/"observer"/spec["id"]/"game"
        result = read(folder/"summary.json")
        assert result["failure"] is None and result["seed"] == spec["seed"] and result["color"] == spec["color"]
        counts = read(folder/"activation.json")
        if spec["stage"] == "population":
            cells[spec["opponent"], spec["color"]] += 1
            samples.update(counts)
            points[spec["opponent"]] += result["score"]
    assert cells == Counter({(o,c):24 for o in ("frozen","misty-resolve") for c in ("white","black")})
    return dict(normalSamples=dict(samples), collectionPointsOutOf48=dict(points), diagnosticOnly=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")
    if args.game is None:
        matches.run(plan, args.plan.resolve(), "observer", ARCHIVE, build, lambda rows:summarize(plan,rows))
    else:
        with patch.object(roster, "closed_audit", audited_result), patch.object(prior, "activation", activation):
            prior.game(plan, args.game)
