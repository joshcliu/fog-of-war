"""Build and exercise the isolated persistent-opponent playing checkpoint on Linux."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.native import changed
from benchmarks.submission_composition.study import read,save,sha,unpack

NAME="Fogitos Persistent Opponent RC1"
ARCHIVE="fogitos-persistent-opponent-rc1.zip"
LIB="sources/misty/fow_rust/src/lib.rs"


def package(parent,archive,source,binary,model_path):
    with zipfile.ZipFile(parent) as src, zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as out:
        manifest=json.loads(src.read("package-manifest.json"))
        extension,=(n for n in manifest["files"] if n.startswith("correctness/native/") and n.endswith(".so"))
        launch=replace(src.read("launch.py").decode(),"Fogitos v5 — combined correctness repair",NAME)
        launch=replace(launch,"    import arena_logging","    import persistent_opponent\n    persistent_opponent.install()\n    import arena_logging")
        changes={"launch.py":launch.encode(),extension:binary,LIB:source.read_bytes(),
                 "persistent_opponent.py":Path(__file__).with_name("playing.py").read_bytes()}
        for n,data in changes.items():
            manifest["files"][n]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=NAME,baseArchiveSha256=sha(parent),experimental=True,modelSha256=sha(model_path))
        changes["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        for entry in src.infolist():
            out.writestr(entry,changes.pop(entry.filename) if entry.filename in changes else src.read(entry))
        for name,data in changes.items():
            entry=zipfile.ZipInfo(name,(2026,11,16,0,0,0))
            entry.create_system=3; entry.external_attr=0o100644 << 16; entry.compress_type=zipfile.ZIP_DEFLATED
            out.writestr(entry,data)


def build(plan,out):
    import referee
    def verify():
        for name,digest in plan["hashes"].items():
            assert sha(ROOT/name)==digest,name
    verify()
    parent=ROOT/plan["parent"]; weights=ROOT/plan["weights"]
    qualification=read(weights.with_name("review.json"))
    assert qualification["passed"] and sha(weights)==qualification["modelSha256"]
    tmp=ROOT/".build"/plan["id"];tmp.mkdir(exist_ok=False)
    orig=tmp/"parent";unpack(parent,orig,plan["parentSha256"])
    rust=tmp/"rust";shutil.copytree(orig/"sources/misty/fow_rust",rust)
    lib=rust/"src/lib.rs";lib.write_text(changed(lib.read_text(),read(weights)))
    home=ROOT/plan["rustBase"];py=ROOT/plan["python"]
    env=dict(os.environ,PATH=str(home/"cargo/bin")+os.pathsep+os.environ["PATH"],RUSTUP_HOME=str(home/"rustup"),
             CARGO_HOME=str(home/"cargo"),CARGO_BUILD_JOBS="4",CARGO_TARGET_DIR=str(tmp/"target"),PYO3_PYTHON=str(py))
    with (out/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--release","--locked","--offline","--interpreter",py,
                        "--out",tmp/"wheels"],cwd=rust,env=env,stdout=log,stderr=log,check=True,timeout=900)
    wheel,=(tmp/"wheels").glob("*.whl")
    with zipfile.ZipFile(wheel) as z:
        name,=(n for n in z.namelist() if n.startswith("fow_rust/") and n.endswith(".so"))
        binary=z.read(name)
    archive=out/ARCHIVE
    package(parent,archive,lib,binary,weights)
    candidate=tmp/"candidate";unpack(archive,candidate,sha(archive))
    for name,folder in (("parent",orig),("off",candidate),("on",candidate)):
        subprocess.run([py,"-B",Path(__file__).with_name("qualify.py"),folder/"correctness/native",name,weights,out/(name+".json")],
                       check=True,timeout=90)
    assert read(out/"parent.json")==read(out/"off.json")
    receipts={}
    for mode,folder in (("parent",orig),("candidate",candidate)):
        metrics=out/(mode+".jsonl")
        proc=referee.Bot([str(py),"-I","-S","-B",str(folder/"launch.py"),"--metrics",str(metrics),"--seed",str(plan["preflightSeed"])],
                         True,180,2)
        try:
            board=referee.FowBoard();proc.observe(referee.observation(board,True),0)
            move,elapsed=proc.move(180)
            proc.proc.stdin.close()
            proc.proc.wait(timeout=10)
        finally:
            proc.close()
        row,=map(json.loads,metrics.read_text().splitlines())
        assert proc.proc.returncode==0 and move in {m.uci() for m in referee.fow_moves(board)}
        assert row["error"] is None and row["move"]==move and row["kingGuard"]["completed"]
        passes=(row.get("persistentOpponent") or {}).get("passes",0)
        assert (passes>0)==(mode=="candidate")
        receipts[mode]=dict(move=move,seconds=elapsed,passes=passes,iterations=row["iterations"])
    verify()
    save(out/"qualification.json",dict(passed=True,archive=sha(archive),native=hashlib.sha256(binary).hexdigest(),
         model=sha(weights),oracle=read(out/"on.json"),wire=receipts,bytes=archive.stat().st_size))


if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--plan",type=Path,required=True)
    plan=read(cli.parse_args().plan)
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",plan)
        try:
            build(plan,out)
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise
