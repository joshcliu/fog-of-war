"""Qualify the generated Rust recurrence locally before occupying a Linux build slot."""
from pathlib import Path
import os
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.native import changed
from benchmarks.submission_composition.study import read,save,sha

if __name__=="__main__":
    with compute_slot("local Rust terminal-path oracle for persistent opponent"):
        plan=read(ROOT/"benchmarks/plans/native-persistent-opponent-2026-11-16-v1.json")
        out=ROOT/"results/local-persistent-opponent-rust-2026-11-16-v1";out.mkdir(exist_ok=False)
        tmp=ROOT/".build/local-persistent-opponent-rust-2026-11-16-v1";tmp.mkdir(exist_ok=False)
        parent=ROOT/plan["parent"]
        assert sha(parent)==plan["parentSha256"]
        prefix="sources/misty/fow_rust/"
        with zipfile.ZipFile(parent) as archive:
            for entry in archive.namelist():
                if entry.startswith(prefix) and not entry.endswith("/"):
                    rel=Path(entry[len(prefix):])
                    assert not rel.is_absolute() and ".." not in rel.parts
                    dst=tmp/"crate"/rel;dst.parent.mkdir(parents=True,exist_ok=True)
                    dst.write_bytes(archive.read(entry))
        model=ROOT/"results/local-native-persistent-opponent-2026-11-16-v1/odds.json"
        source=tmp/"crate/src/lib.rs";source.write_text(changed(source.read_text(),read(model)))
        py=ROOT/".build/misty-macos-descendant-diagnostic-v1/venv/bin/python"
        env=dict(os.environ,CARGO_BUILD_JOBS="4",PYO3_PYTHON=str(py),CARGO_TARGET_DIR=str(tmp/"target"))
        with (out/"build.log").open("x") as log:
            subprocess.run([py.parent/"maturin","build","--locked","--offline","--release","--interpreter",py,"--out",tmp/"wheels"],
                           cwd=tmp/"crate",env=env,stdout=log,stderr=log,check=True,timeout=600)
        wheel,=(tmp/"wheels").glob("*.whl")
        with zipfile.ZipFile(wheel) as z:
            z.extractall(tmp/"native")
        for mode in ("off","on"):
            subprocess.run([py,"-B",Path(__file__).with_name("qualify.py"),tmp/"native",mode,model,out/(mode+".json")],
                           check=True,timeout=120)
        save(out/"review.json",dict(passed=True,source=sha(source),package=sha(wheel),model=sha(model),
             offPasses=read(out/"off.json")["passes"],typed=read(out/"on.json")))
