"""Build both Mac extensions from the same archived RC2 source under the compute lock."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compiled_reach.wide_refine import faster_native, install_turn_limit
from benchmarks.compute_slot import compute_slot

PLAN = ROOT / "benchmarks/plans/wide-refine-608-mac-v1.json"
CONFIG = json.loads(PLAN.read_text())
WORK = ROOT / ".build" / CONFIG["id"]
OUT = ROOT / "results" / CONFIG["id"]
STOCKFISH = ROOT / ".build/misty-macos-descendant-diagnostic-v1/stockfish/stockfish/stockfish-macos-m1-apple-silicon"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open("x") as handle:
        json.dump(data, handle, indent=2, allow_nan=False)
        handle.write("\n")


def build():
    archive = ROOT / CONFIG["parentArchive"]
    assert sha(archive) == CONFIG["archiveSha256"]
    WORK.mkdir()
    OUT.mkdir()
    shutil.copyfile(PLAN, OUT / "protocol.json")
    payload = WORK / "package"
    with ZipFile(archive) as package:
        for name in package.namelist():
            if name.startswith(("sources/misty/fow_rust/", "correctness/source/", "benchmarks/", "vendor/")):
                package.extract(name, payload)
    shutil.copytree(payload / "correctness/source", WORK / "refinement")
    install_turn_limit(WORK / "refinement")
    crate = payload / "sources/misty/fow_rust"
    modified = WORK / "fast-crate"
    shutil.copytree(crate, modified)
    lib = modified / "src/lib.rs"
    lib.write_text(faster_native(lib.read_text()))
    record = dict(host=platform.platform(), machine=platform.machine(), python=sys.version,
                  rust=subprocess.check_output(["rustc", "--version"], text=True).strip(),
                  stockfish=sha(STOCKFISH), archive=sha(archive), protocol=sha(PLAN),
                  solver=sha(WORK / "refinement/src/fow_chess/cfr/gt_cfr.py"),
                  runtime=sha(WORK / "refinement/src/fow_bounded.py"), builds={})
    for label, source in [("compiled", crate), ("fast", modified)]:
        dest = WORK / label
        with (OUT / (label + "-build.log")).open("x") as log:
            subprocess.run([Path(sys.executable).parent / "maturin", "build", "--release", "--locked",
                            "--offline", "--interpreter", sys.executable, "--out", dest / "wheels"],
                           env=dict(os.environ, CARGO_TARGET_DIR=str(dest / "target"), CARGO_BUILD_JOBS="4",
                                    PYO3_PYTHON=sys.executable), cwd=source, stdout=log,
                           stderr=subprocess.STDOUT, check=True)
        wheel, = (dest / "wheels").glob("*.whl")
        with ZipFile(wheel) as z:
            z.extractall(dest / "native")
        so, = (dest / "native/fow_rust").glob("*.so")
        record["builds"][label] = dict(source=sha(source / "src/lib.rs"), extension=sha(so))
    assert record["builds"]["compiled"]["extension"] != record["builds"]["fast"]["extension"]
    write(OUT / "build.json", record)


if __name__ == "__main__":
    with compute_slot(CONFIG["id"] + " build"):
        build()
