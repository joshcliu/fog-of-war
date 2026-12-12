"""Compile the belief-only change from the frozen release and verify the standalone native import."""
from pathlib import Path
import os
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.live_belief.native import PATH,changed,controller
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def build(plan):
    p=read(plan)
    work=ROOT/".build"/p["id"]
    out=ROOT/"results"/p["id"]
    work.mkdir(exist_ok=False)
    out.mkdir(exist_ok=False)
    for n,h in p["pins"].items():assert sha(ROOT/n)==h,n
    archive=ROOT/p["parent"]
    assert sha(archive)==p["parentSha256"]
    with zipfile.ZipFile(archive) as src:
        for entry in src.infolist():
            if entry.filename.startswith("sources/misty/fow_rust/"):
                src.extract(entry,work)
        adapter="benchmarks/misty_deadline_contract/adapter.py"
        patched=controller(src.read(adapter).decode())
        compile(patched,adapter,"exec")
        (work/"controller.py").write_text(patched)
    crate=work/"sources/misty/fow_rust"
    rs=work/PATH
    rs.write_text(changed(rs.read_text()))
    py=Path(sys.executable)
    env=dict(os.environ,CARGO_BUILD_JOBS="4",PYO3_PYTHON=str(py),CARGO_TARGET_DIR=str(work/"target"))
    with (out/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--locked","--offline","--release","--interpreter",py,
                        "--out",work/"wheels"],cwd=crate,env=env,stdout=log,stderr=log,check=True,timeout=600)
    wheel,=(work/"wheels").glob("*.whl")
    with zipfile.ZipFile(wheel) as z:z.extractall(work/"native")
    save(out/"build.json",dict(wheel=sha(wheel),native=sha(next((work/"native/fow_rust").glob("*.so"))),
                               source=sha(rs),controller=sha(work/"controller.py"),parent=sha(archive),platform=sys.platform))
    print("Mac diagnostic wheel",sha(wheel))


if __name__=="__main__":
    with compute_slot("build the opt-in history survival filter"):
        build(Path(sys.argv[1]))
