"""Build and pin three v5 descendants, compiling each changed native component once."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

from benchmarks.history_frontier import scheduler
from benchmarks.king_posterior.build import ADAPTER, SOLVER, adapt_solver
from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, sha

HERE = Path(__file__).resolve().parent
RUST = "sources/misty/fow_rust/src/bounded.rs"
ARMS = ("weight", "deep", "both")


def controller(source, weighted, deep):
    if weighted:
        source = replace(source,"        self.decision=None\n\n    def accept","        self.decision=None\n        import history_weights\n        history_weights.initialize(self,seed)\n\n    def accept")
        marker = "            if mover==self.side:"
        source = replace(source,marker, "            self.frontier_filter.events.append((text,self.own.uci() if mover==self.side else ''))\n"+marker)
        marker = "        self.accept(observations)"
        source = replace(source,marker,"        import history_weights\n        history_weights.begin(self)\n"+marker+
                         "\n        self.frontier_filter.work(min(search_end,start+min(.040,.05*allowance)))")
        marker = "        self.own=chosen"
        source = replace(source,marker, """        f=self.frontier_filter
        row['historyWeight']=dict(**f.telemetry, depth=f.depth, events=len(f.events), particles=len(f.rows),
                                  rewinds=f.rewinds, seconds=f.spent)
""" + marker)
    if deep:
        source = replace(source,"        self.own=chosen",
                         "        row['deepFrontier']=self.enum.native.frontier_stats()\n        self.own=chosen")
    compile(source,ADAPTER,"exec")
    return source.encode()


def compile_parts(p,root,work):
    crate=work/"crate"
    shutil.copytree(root/"sources/misty/fow_rust",crate)
    bounded = crate/"src/bounded.rs"
    rust = scheduler.source(bounded.read_text())
    bounded.write_text(rust)
    env=dict(os.environ,CARGO_BUILD_JOBS="4",PYO3_PYTHON=str(ROOT/p["python"]),CARGO_TARGET_DIR=str(work/"target"))
    tools=ROOT/p["rustBase"]
    if tools.is_dir():
        env.update(PATH=str(tools/"cargo/bin")+os.pathsep+env["PATH"], RUSTUP_HOME=str(tools/"rustup"),CARGO_HOME=str(tools/"cargo"))
    py=ROOT/p["python"]
    with (work/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--locked","--offline","--release","--interpreter",py,"--out",work/"wheels"],
                       cwd=crate,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True)
        subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",str(HERE/"paths.cpp"),"-o",str(work/"history-frontier.so")],
                       stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
    wheel,=(work/"wheels").glob("*.whl")
    with zipfile.ZipFile(wheel) as w:
        module,=(n for n in w.namelist() if n.startswith("fow_rust/") and n.endswith(".so"))
        binary=w.read(module)
    return rust.encode(),binary


def archives(p, parent, work):
    rust,binary=compile_parts(p,work/"release",work)
    with zipfile.ZipFile(parent) as src:
        template=index(src)
        native,=(n for n in template["files"] if n.startswith("correctness/native/") and n.endswith(".so"))
        for arm in ARMS:
            weighted,deep=arm in ("weight","both"),arm in ("deep","both")
            launch=replace(src.read("launch.py").decode(),p["labels"]["release"],p["labels"][arm])
            changes={"launch.py":launch.encode(),ADAPTER:controller(src.read(ADAPTER).decode(),weighted,deep)}
            if deep:
                changes.update({RUST:rust,native:binary})
            if weighted:
                solver=adapt_solver(src.read(SOLVER).decode()).replace("king_posterior","history_weights")
                compile(solver,SOLVER,"exec")
                changes.update({SOLVER:solver.encode(),"history_weights.py":(HERE/"weighting.py").read_bytes(),
                                "history-odds.json":(ROOT/p["odds"]).read_bytes(),"history-head.json":(ROOT/p["head"]).read_bytes(),
                                "history-frontier.so":(work/"history-frontier.so").read_bytes()})
            manifest=copy.deepcopy(template)
            manifest.update(candidate=p["labels"][arm],baseArchiveSha256=sha(parent),experimental=True)
            for name,data in changes.items():
                manifest["files"][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
            changes["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
            with zipfile.ZipFile(work/(arm+".zip"),"x") as dest:
                for entry in src.infolist():
                    data=changes.pop(entry.filename,None)
                    # ZipFile updates the destination entry's offsets and CRC in place.
                    dest.writestr(copy.copy(entry),src.read(entry) if data is None else data)
                for name,data in changes.items():
                    entry=zipfile.ZipInfo(name,(2026,11,17,0,0,0))
                    entry.compress_type=zipfile.ZIP_DEFLATED
                    entry.external_attr=0o100644<<16
                    dest.writestr(entry,data)
