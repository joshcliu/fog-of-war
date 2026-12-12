"""Produce a standalone Linux player using the same bounded enumerator and neural/search stack as v5."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

from benchmarks.live_belief import native
from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT,read,save,sha,unpack
from benchmarks.persistent_opponent.package_repair import wire

NAME="Fogitos Live Belief RC1"
ARCHIVE="fogitos-live-belief-rc1.zip"
ADAPTER="benchmarks/misty_deadline_contract/adapter.py"
CLOCK="benchmarks/misty_idle_budget/policy.py"


def telemetry(source):
    anchor="        self.enum.idle_report = None\n        try:"
    source=replace(source,anchor,anchor.replace("        try:","        before = self.enum.native.live_exclusions()\n        try:"))
    anchor="            row['idleBeliefBudget'] = self.enum.idle_report"
    return replace(source,anchor,anchor+"""
            own, opponent = self.enum.native.live_exclusions()
            row['liveBelief'] = dict(excludedOwn=own-before[0], excludedOpponent=opponent-before[1],
                                     cumulativeOwn=own, cumulativeOpponent=opponent)""")


def build(p,out):
    py=ROOT/p["python"]
    work=ROOT/".build"/p["id"]
    work.mkdir(exist_ok=False)
    parent=ROOT/p["archives"]["release"]
    old=out/"release/package"
    crate=work/"crate"
    shutil.copytree(old/"sources/misty/fow_rust",crate)
    source=crate/"src/bounded.rs"
    source.write_text(native.changed(source.read_text()))
    tools=ROOT/p["rustBase"]
    env=dict(os.environ,PATH=str(tools/"cargo/bin")+os.pathsep+os.environ["PATH"],RUSTUP_HOME=str(tools/"rustup"),
             CARGO_HOME=str(tools/"cargo"),PYO3_PYTHON=str(py),CARGO_TARGET_DIR=str(work/"target"),CARGO_BUILD_JOBS="4")
    with (out/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--locked","--offline","--release","--interpreter",py,"--out",work/"wheels"],
                       cwd=crate,env=env,stdout=log,stderr=log,timeout=900,check=True)
    wheel,=(work/"wheels").glob("*.whl")
    archive=out/ARCHIVE
    with zipfile.ZipFile(wheel) as w, zipfile.ZipFile(parent) as src, zipfile.ZipFile(archive,"x") as dst:
        module,=(n for n in w.namelist() if n.startswith("fow_rust/") and n.endswith(".so"))
        manifest=index(src)
        binary,=(n for n in manifest["files"] if n.startswith("correctness/native/") and n.endswith(".so"))
        changes={binary:w.read(module),native.PATH:source.read_bytes(),
                 ADAPTER:native.controller(src.read(ADAPTER).decode()).encode(),CLOCK:telemetry(src.read(CLOCK).decode()).encode(),
                 "README.md":Path(__file__).with_name("README-package.md").read_bytes(),
                 "launch.py":replace(src.read("launch.py").decode(),p["labels"]["release"],NAME).encode()}
        for name,data in changes.items():
            manifest["files"][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=NAME,baseArchiveSha256=sha(parent),experimental=True,arenaValidated=False,
                        strengthScreenComplete=False)
        changes["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        for entry in src.infolist():
            dst.writestr(entry,changes[entry.filename] if entry.filename in changes else src.read(entry))
    playing=out/"live/package"
    unpack(archive,playing,sha(archive))
    for label,directory,mode in (("original",old,"off"),("disabled",playing,"off"),("live",playing,"live")):
        subprocess.run([py,"-B",Path(__file__).with_name("qualification.py"),directory/"correctness/native",
                        ROOT/p["privatePlan"],mode,out/(label+"-oracle.json")],check=True,timeout=400)
    assert read(out/"original-oracle.json")==read(out/"disabled-oracle.json")
    result=read(out/"live-oracle.json")
    assert result==read(ROOT/p["localOracle"]) and result["passed"]
    wire_result=wire(py,playing,out/"wire.jsonl",p["wireSeed"])
    row,=map(json.loads,(out/"wire.jsonl").read_text().splitlines())
    assert row["liveBelief"]["cumulativeOwn"]==row["liveBelief"]["cumulativeOpponent"]==0
    assert read(out/"wire.launch.json")["candidate"]==NAME
    receipt=dict(archive=sha(archive),native=manifest["files"][binary]["sha256"],passed=True,
                 matchedEndpoints=2*len(result["cases"]),replay=result["totals"],wire=wire_result)
    save(out/"qualification.json",receipt)
    return receipt
