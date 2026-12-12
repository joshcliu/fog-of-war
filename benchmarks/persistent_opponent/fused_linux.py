"""Qualify fused opponent-type search on Linux and seal its standalone research ZIP."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.fused import changed
from benchmarks.persistent_opponent.fused_review import compare
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha, unpack

NAME="Fogitos Persistent Opponent RC2"


def make_zip(original, target, source, binary):
    with zipfile.ZipFile(original) as parent, zipfile.ZipFile(target,"x") as child:
        manifest=json.loads(parent.read("package-manifest.json"))
        lib,=(n for n in manifest["files"] if n.startswith("correctness/native/") and n.endswith(".so"))
        launch=parent.read("launch.py").decode()
        assert launch.count("Fogitos Persistent Opponent RC1")==1
        edits={lib:binary,"sources/misty/fow_rust/src/lib.rs":source.read_bytes(),
               "launch.py":launch.replace("Fogitos Persistent Opponent RC1",NAME).encode()}
        for name,data in edits.items():
            manifest["files"][name]=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
        manifest.update(candidate=NAME,rootTypeReference=sha(original))
        edits["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        for entry in parent.infolist():
            child.writestr(entry,edits[entry.filename] if entry.filename in edits else parent.read(entry))


def qualify(plan,out):
    pins={**plan["hashes"],**plan["remoteHashes"]}
    def check():
        for n,h in pins.items():assert sha(ROOT/n)==h,n
    check()
    original=ROOT/plan["parent"];py=ROOT/plan["python"];odds=ROOT/plan["weights"]
    work=ROOT/".build"/plan["id"];work.mkdir(exist_ok=False)
    ref=work/"reference";unpack(original,ref,pins[plan["parent"]])
    crate=work/"crate";shutil.copytree(ref/"sources/misty/fow_rust",crate)
    src=crate/"src/lib.rs";src.write_text(changed(src.read_text()))
    home=ROOT/plan["rustBase"]
    env=dict(os.environ,PATH=str(home/"cargo/bin")+os.pathsep+os.environ["PATH"],RUSTUP_HOME=str(home/"rustup"),
             CARGO_HOME=str(home/"cargo"),CARGO_BUILD_JOBS="4",CARGO_TARGET_DIR=str(work/"target"),PYO3_PYTHON=str(py))
    with (out/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--release","--locked","--offline","--interpreter",py,"--out",work/"wheels"],
                       cwd=crate,env=env,stdout=log,stderr=log,check=True,timeout=600)
    wheel,=(work/"wheels").glob("*.whl")
    with zipfile.ZipFile(wheel) as z:
        so,=(n for n in z.namelist() if n.startswith("fow_rust/") and n.endswith(".so"))
        binary=z.read(so)
    archive=out/"fogitos-persistent-opponent-rc2.zip"
    make_zip(original,archive,src,binary)
    target=work/"candidate";unpack(archive,target,sha(archive))
    folders={"reference":ref,"fused":target}
    for mode in ("off","on"):
        for label,folder in folders.items():
            subprocess.run([py,"-B",Path(__file__).with_name("qualify.py"),folder/"correctness/native",mode,odds,
                            out/f"{label}-{mode}.json"],check=True,timeout=120)
        compare(read(out/f"reference-{mode}.json"),read(out/f"fused-{mode}.json"))
    def probe(mode,case,timing):
        cmd=[py,"-B",Path(__file__).with_name("fused_review.py"),"--native",folders[mode]/"correctness/native","--case",case]
        if timing:cmd.append("--timing")
        return json.loads(subprocess.run(cmd,check=True,capture_output=True,text=True).stdout)
    for case in plan["cases"]:
        compare(probe("reference",case,False),probe("fused",case,False))
    save(out/"parity.json",dict(cases=plan["cases"],passed=True))
    measured=[]
    for case in plan["cases"]:
        vals={k:[] for k in folders}
        for order in (list(folders),list(reversed(folders)),list(folders)):
            for label in order:vals[label].append(probe(label,case,True))
        measured.append(dict(case=case,times=vals,gain=statistics.median(vals["reference"])/statistics.median(vals["fused"])))
    receipts={}
    for name,folder in folders.items():
        receipts[name]=wire(py,folder,out/(name+".jsonl"),plan["preflightSeed"])
        assert receipts[name]["passes"]>0
        assert read(out/(name+".launch.json"))["candidate"]==("Fogitos Persistent Opponent RC1" if name=="reference" else NAME)
    gains=[r["gain"] for r in measured];check()
    save(out/"review.json",dict(passed=statistics.median(gains)>=1.2 and min(gains)>=1,medianSpeedup=statistics.median(gains),
        minimumSpeedup=min(gains),timings=measured,wire=receipts,archive=sha(archive),native=hashlib.sha256(binary).hexdigest(),
        model=pins[plan["weights"]],matchedGames=0))


if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--plan",type=Path,required=True)
    p=read(cli.parse_args().plan)
    with compute_slot(p["id"]):
        out=ROOT/p["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
        try:qualify(p,out)
        except BaseException as error:
            save(out/"failure.json",dict(error=repr(error),detail=getattr(error,"private_diagnostics","")))
            raise
