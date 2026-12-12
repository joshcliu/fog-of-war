"""Build and qualify the Linux port of the Mac 128-root refinement experiment."""
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
from zipfile import ZipFile

from benchmarks.compiled_reach.wide_refine import faster_native, install_turn_limit
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, read, save, sha, unpack

NAME = "Fogitos Wide Refinement 128 RC1"
ARCHIVE = "fogitos-wide-refinement-128-rc1.zip"
LIB = "sources/misty/fow_rust/src/lib.rs"
RUNTIME = "correctness/source/src/fow_bounded.py"
SOLVER = "correctness/source/src/fow_chess/cfr/gt_cfr.py"
POLICY = "benchmarks/misty_catastrophe_shortcircuit/policy.py"
ADAPTER = "benchmarks/misty_deadline_contract/adapter.py"


def configure_controller(source):
    anchor = "        if catastrophe_shortcircuit:"
    return replace(source, anchor, """        import fow_bounded
        assert self.strategy._i_sample_size == 32
        self.strategy._i_sample_size = 128
        fow_bounded.ENABLE_TREE_REFINEMENT = True
""" + anchor)


def telemetry(source):
    anchor = "        self.own=chosen"
    return replace(source, anchor, """        row['wideRefinement'] = dict(
            requested=self.strategy._i_sample_size,
            frozenNodes=getattr(turn, 'growth_frozen_nodes', None),
            beforeFreezeCheckpoint=getattr(turn, 'growth_frozen_after_checkpoint', None))
""" + anchor)


def build(plan, output):
    work = ROOT / ".build" / plan["id"]
    work.mkdir()
    parent = ROOT / plan["compiledParent"]
    base = work / "compiled"
    unpack(parent, base, plan["remoteHashes"][plan["compiledParent"]])
    install_turn_limit(base / "correctness/source")
    lib = base / LIB
    lib.write_text(faster_native(lib.read_text()))
    for name, key in [(LIB, "source"), (RUNTIME, "runtime"), (SOLVER, "solver")]:
        assert sha(base / name) == plan["macSource"][key], name
    py = ROOT / plan["python"]
    tools = ROOT / plan["rustBase"]
    env = dict(os.environ, PATH=str(tools/"cargo/bin")+os.pathsep+os.environ["PATH"],
               CARGO_HOME=str(tools/"cargo"), RUSTUP_HOME=str(tools/"rustup"),
               PYO3_PYTHON=str(py), CARGO_BUILD_JOBS="4", CARGO_TARGET_DIR=str(work/"target"))
    with (output / "build.log").open("x") as log:
        subprocess.run([py.parent/"maturin", "build", "--release", "--locked", "--offline",
                        "--interpreter", py, "--out", work/"wheels"], cwd=lib.parents[1], env=env,
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=900)
    wheel, = (work/"wheels").glob("*.whl")
    archive = output / ARCHIVE
    with ZipFile(wheel) as w, ZipFile(parent) as src, ZipFile(archive, "x") as dst:
        module, = (n for n in w.namelist() if n.startswith("fow_rust/") and n.endswith(".so"))
        manifest = index(src)
        binary, = (n for n in manifest["files"] if n.startswith("correctness/native/") and n.endswith(".so"))
        changes = {n: (base/n).read_bytes() for n in (LIB, RUNTIME, SOLVER)}
        changes.update({binary: w.read(module), POLICY: configure_controller(src.read(POLICY).decode()).encode(),
                        ADAPTER: telemetry(src.read(ADAPTER).decode()).encode(),
                        "launch.py": replace(src.read("launch.py").decode(), manifest["candidate"], NAME).encode()})
        for name, data in changes.items():
            if name.endswith(".py"):
                compile(data, name, "exec")
            manifest["files"][name] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=NAME, baseArchiveSha256=sha(parent), arenaValidated=False, experimental=True)
        changes["package-manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode()
        for entry in src.infolist():
            data = changes[entry.filename] if entry.filename in changes else src.read(entry)
            dst.writestr(copy(entry), data)
    candidate = output / "wide/package"
    digest = sha(archive)
    unpack(archive, candidate, digest)
    probe = Path(__file__).with_name("wide_probe.py")
    snapshots = []
    for label, package in [("parent", base), ("wide", candidate)]:
        dest = output / (label + "-native.json")
        subprocess.run([py, "-B", probe, package/"correctness/native", "fixed", dest], check=True, timeout=180)
        result = read(dest)
        assert result["oracle"]["passed"] and result["oracle"]["passes"] == 216
        snapshots.append((result["oracle"], result["mutations"], [g["hashes"] for g in result["graphs"]]))
    assert snapshots[0] == snapshots[1]
    assert read(output/"parent-native.json")["native"] != read(output/"wide-native.json")["native"]
    metrics = output / "wire.jsonl"
    opened = wire(py, candidate, metrics, plan["wireSeed"])
    row, = map(json.loads, metrics.read_text().splitlines())
    assert row["wideRefinement"]["requested"] == 128 and read(output/"wire.launch.json")["candidate"] == NAME
    receipt = dict(archive=digest, native=sha(candidate/binary), source=sha(lib), wire=opened,
                   exactFixedWork=True, arithmeticChecks=216, treeMutations=len(snapshots[0][1]))
    save(output/"qualification.json", receipt)
    return receipt
