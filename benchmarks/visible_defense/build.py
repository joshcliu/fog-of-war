"""Build the standalone Linux candidate from the pinned plain-slip solver."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

from benchmarks.visible_defense import native
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, read, save, sha, unpack
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.opponent_slip.native import replace


def build(plan, out):
    py = ROOT / plan["python"]
    parent = ROOT / plan["archives"]["slip"]
    work = ROOT / ".build" / plan["id"]
    work.mkdir(exist_ok=False)
    slip = out / "slip/package"
    crate = work / "crate"
    shutil.copytree(slip / "sources/misty/fow_rust", crate)
    source = crate / "src/lib.rs"
    source.write_text(native.native(source.read_text()))
    tools = ROOT / plan["rustBase"]
    env = dict(os.environ, PATH=str(tools/"cargo/bin")+os.pathsep+os.environ["PATH"],
               RUSTUP_HOME=str(tools/"rustup"), CARGO_HOME=str(tools/"cargo"), CARGO_BUILD_JOBS="4",
               PYO3_PYTHON=str(py), CARGO_TARGET_DIR=str(work/"target"))
    with (out/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--release","--locked","--offline","--interpreter",py,
                        "--out",work/"wheels"],cwd=crate,env=env,stdout=log,stderr=log,check=True,timeout=900)
    wheel, = (work/"wheels").glob("*.whl")
    archive = out / native.ARCHIVE
    with zipfile.ZipFile(wheel) as w, zipfile.ZipFile(parent) as orig, zipfile.ZipFile(archive,"x") as dest:
        module, = (n for n in w.namelist() if n.startswith("fow_rust/") and n.endswith(".so"))
        manifest = index(orig)
        binary, = (n for n in manifest["files"] if n.startswith("correctness/native/") and n.endswith(".so"))
        changed = {native.LIB:source.read_bytes(), binary:w.read(module),
                   native.MIRROR:native.mirror(orig.read(native.MIRROR).decode()).encode(),
                   "opponent_slip.py":native.actor(orig.read("opponent_slip.py").decode()).encode(),
                   "launch.py":replace(orig.read("launch.py").decode(),manifest["candidate"],native.NAME).encode(),
                   "README.md":Path(__file__).with_name("README-package.md").read_bytes()}
        for name,data in changed.items():
            manifest["files"][name] = dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=native.NAME, slipParentArchive=sha(parent), experimental=True,
                        arenaValidated=False, strengthScreenComplete=False)
        changed["package-manifest.json"] = (json.dumps(manifest,indent=2)+"\n").encode()
        for entry in orig.infolist():
            dest.writestr(entry,changed[entry.filename] if entry.filename in changed else orig.read(entry))
    dest = out/"visible/package"
    unpack(archive,dest,sha(archive))
    for mode in ("off","on"):
        for name, directory in (("plain",slip),("candidate",dest)):
            subprocess.run([py,"-B",ROOT/"benchmarks/opponent_slip/qualify.py",directory/"correctness/native",
                            mode,out/f"{name}-{mode}.json"],check=True,timeout=120)
        assert read(out/f"plain-{mode}.json")==read(out/f"candidate-{mode}.json")
    subprocess.run([py,"-B",Path(__file__).with_name("qualify.py"),dest/"correctness/native",out/"oracle.json"],
                   check=True,timeout=180)
    wire_result = wire(py,dest,out/"wire.jsonl",plan["wireSeed"])
    row, = map(json.loads,(out/"wire.jsonl").read_text().splitlines())
    counts = row["visibleReplies"]
    assert counts["menus"] > 0 and counts["missing"] == 0 and row["opponentSlip"]["changedSetVisits"] > 0
    assert read(out/"wire.launch.json")["candidate"]==native.NAME
    receipt = dict(name=native.NAME, archive=sha(archive),native=manifest["files"][binary]["sha256"],
                   wire=wire_result,replyCounts=counts,oracle=read(out/"oracle.json"),passed=True)
    save(out/"qualification.json",receipt)
    return receipt
