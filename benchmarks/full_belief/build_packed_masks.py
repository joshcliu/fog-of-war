"""Build an isolated copy of the pinned crate with a read-only belief export."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

HERE = Path(__file__).parent
PLAN = HERE / "packed_masks_design.json"


def build():
    plan = read(PLAN)
    source = ROOT / plan["crate"]
    assert sha(source / "src/bounded.rs") == plan["bounded"]
    assert sha(source / "src/lib.rs") == plan["lib"]
    work, out = (ROOT / leaf / plan["id"] for leaf in (".build", "results"))
    work.mkdir(exist_ok=False)
    out.mkdir(exist_ok=False)
    crate = work / "crate"
    shutil.copytree(source, crate)
    bounded = crate / "src/bounded.rs"
    anchor = "    fn get_by_index("
    original = bounded.read_text()
    assert original.count(anchor) == 1
    method = HERE / "packed_masks.rs.inc"
    bounded.write_text(original.replace(anchor, method.read_text() + anchor))
    maturin = shutil.which("maturin") or ROOT / ".build/misty-macos-descendant-diagnostic-v1/venv/bin/maturin"
    env = dict(os.environ, CARGO_TARGET_DIR=str(work / "target"), PYO3_PYTHON=sys.executable,
               CARGO_BUILD_JOBS="4")
    with (out / "build.log").open("x") as log:
        subprocess.run([maturin, "build", "--offline", "--locked", "--release", "--interpreter",
                        sys.executable, "--out", work / "wheels"], cwd=crate, env=env, stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=600)
    wheel, = (work / "wheels").glob("*.whl")
    with ZipFile(wheel) as archive:
        archive.extractall(work / "native")
    binary, = (work / "native/fow_rust").glob("*.so")
    save(out / "build.json", dict(protocol=sha(PLAN), builder=sha(Path(__file__)), method=sha(method),
            native=sha(binary), originalBounded=sha(source / "src/bounded.rs"),
            isolatedBounded=sha(bounded), sources={str(p.relative_to(source)):sha(p)
                for p in sorted(source.rglob("*")) if p.is_file()}))


if __name__ == "__main__":
    with compute_slot("isolated local read-only packed belief build"):
        build()
