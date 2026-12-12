"""Build and qualify a standalone private-reply checkpoint from the sealed two-type solver."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.contextual_search import response
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha, unpack


def package(original, output, rust, binary, head):
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(output,"x") as dst:
        manifest=json.loads(src.read("package-manifest.json"))
        lib,=(n for n in manifest["files"] if n.startswith("correctness/native/") and n.endswith(".so"))
        edits={lib:binary,"sources/misty/fow_rust/src/lib.rs":rust.read_bytes(),
               response.MIRROR:response.mirror(src.read(response.MIRROR).decode()).encode(),
               "persistent_opponent.py":response.actor(src.read("persistent_opponent.py").decode()).encode(),
               "launch.py":replace(src.read("launch.py").decode(),"Fogitos Persistent Opponent RC1",response.NAME).encode()}
        for name,data in edits.items():
            manifest["files"][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=response.NAME,privateReplyWeights=sha(head),twoTypeParent=sha(original))
        edits["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        for entry in src.infolist():
            dst.writestr(entry,edits[entry.filename] if entry.filename in edits else src.read(entry))


def build(plan, output):
    work=ROOT/".build"/plan["id"]; work.mkdir(exist_ok=False)
    parent=ROOT/plan["parent"]; py=ROOT/plan["python"]; head=ROOT/plan["head"]; odds=ROOT/plan["weights"]
    parent_dir=work/"parent";unpack(parent,parent_dir,plan["remoteHashes"][plan["parent"]])
    crate=work/"crate";shutil.copytree(parent_dir/"sources/misty/fow_rust",crate)
    src=crate/"src/lib.rs";src.write_text(response.native(src.read_text(),read(head)))
    tools=ROOT/plan["rustBase"]
    env=dict(os.environ,PATH=str(tools/"cargo/bin")+os.pathsep+os.environ["PATH"],RUSTUP_HOME=str(tools/"rustup"),
             CARGO_HOME=str(tools/"cargo"),CARGO_BUILD_JOBS="4",PYO3_PYTHON=str(py),CARGO_TARGET_DIR=str(work/"target"))
    with (output/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--release","--locked","--offline","--interpreter",py,"--out",work/"wheels"],
                       cwd=crate,env=env,stdout=log,stderr=log,check=True,timeout=900)
    wheel,=(work/"wheels").glob("*.whl")
    with zipfile.ZipFile(wheel) as z:
        lib,=(n for n in z.namelist() if n.startswith("fow_rust/") and n.endswith(".so"))
        binary=z.read(lib)
    archive=output/"fogitos-private-replies-rc1.zip";package(parent,archive,src,binary,head)
    for arm,file in (("replies",archive),("release",ROOT/plan["release"])):
        dest=output/arm
        dest.mkdir()
        unpack(file,dest/"package",sha(file))
    model=output/"replies/package";release=output/"release/package"
    for label,directory in (("reference",release),("off",model)):
        subprocess.run([py,"-B",ROOT/"benchmarks/persistent_opponent/qualify.py",directory/"correctness/native",
                        "off",odds,output/(label+".json")],check=True,timeout=120)
    assert read(output/"off.json")==read(output/"reference.json")
    subprocess.run([py,"-B",Path(__file__).with_name("check_reply.py"),model/"correctness/native",odds,head,
                    output/"native-oracle.json"],check=True,timeout=120)
    res=wire(py,model,output/"wire.jsonl",plan["wireSeed"])
    row,=map(json.loads,(output/"wire.jsonl").read_text().splitlines())
    assert res["passes"] and row["contextReplies"]["used"]>0 and not row["contextReplies"]["missing"],row["contextReplies"]
    assert read(output/"wire.launch.json")["candidate"]==response.NAME
    receipt=dict(archive=sha(archive),native=hashlib.sha256(binary).hexdigest(),model=sha(head),endpoints=sha(odds),
                 parent=sha(parent),release=sha(ROOT/plan["release"]),wire=res,context=row["contextReplies"],passed=True)
    save(output/"qualification.json",receipt)
    return receipt

