"""Compile and compare both recurrences on identical Fog of War chess trees."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.fused import changed
from benchmarks.persistent_opponent.fixed_cost import FIXTURES, PYTHON
from benchmarks.submission_composition.study import read, save, sha

STUDY="fused-opponent-types-2026-11-16-v1"
PARENT=ROOT/".build/local-persistent-opponent-rust-2026-11-16-v1"


def probe(native, case, timing):
    sys.path.insert(0,str(native))
    import fow_rust
    from benchmarks.packed_reach.probe import setup
    from benchmarks.misty_counterfactual_repair.checks import snapshot
    g=read(case)
    e,infos=setup(g,False)
    args=g["roots"],g["perspective"],g["weights"]
    fow_rust.EqEngine.enable_root_opponent_type()
    if timing:
        for _ in range(12):e.equilibrium_pass_reach_weighted(*args)
        start=time.process_time_ns()
        for _ in range(100):e.equilibrium_pass_reach_weighted(*args)
        return (time.process_time_ns()-start)*1e-9
    snaps=[]
    for i in range(1,65):
        e.equilibrium_pass_reach_weighted(*args)
        if i in (1,8,32,64):
            snaps.append([snapshot(e,infos),e.root_node_values(args[0],args[1]),e.root_child_values(args[0],args[1])])
    return snaps


def compare(a,b):
    if type(a)!=type(b):raise ValueError("representation changed")
    if isinstance(a,dict):
        assert a.keys()==b.keys()
        for key in a:compare(a[key],b[key])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):compare(x,y)
    elif isinstance(a,float):
        if not math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8):
            raise ValueError(f"numerical discrepancy {a} vs {b}")
    else:assert a==b


def study():
    plan=read(ROOT/"benchmarks/plans"/(STUDY+".json"))
    parent=read(ROOT/plan["parent"])
    tmp=ROOT/".build"/STUDY;tmp.mkdir(exist_ok=False)
    out=ROOT/"results"/("local-"+STUDY);out.mkdir(exist_ok=False)
    try:
        src=tmp/"crate";shutil.copytree(PARENT/"crate",src)
        file=src/"src/lib.rs";assert sha(file)==parent["source"]
        file.write_text(changed(file.read_text()))
        env=dict(os.environ,CARGO_BUILD_JOBS="4",PYO3_PYTHON=str(PYTHON),CARGO_TARGET_DIR=str(tmp/"target"))
        with (out/"build.log").open("x") as log:
            subprocess.run([PYTHON.parent/"maturin","build","--release","--locked","--offline","--interpreter",PYTHON,
                "--out",tmp/"wheels"],cwd=src,env=env,stdout=log,stderr=log,check=True,timeout=600)
        wheel,=(tmp/"wheels").glob("*.whl");new=tmp/"native"
        with zipfile.ZipFile(wheel) as archive:archive.extractall(new)
        odds=ROOT/"results/local-native-persistent-opponent-2026-11-16-v1/odds.json"
        for mode in ("off","on"):
            output=out/(mode+".json")
            subprocess.run([PYTHON,"-B",Path(__file__).with_name("qualify.py"),new,mode,odds,output],check=True)
            compare(read(output),read((ROOT/plan["parent"]).parent/output.name))
        folders={"reference":PARENT/"native","fused":new}
        def run(mode,case,timing=False):
            cmd=[PYTHON,"-B",__file__,"--native",folders[mode],"--case",case]
            if timing:cmd.append("--timing")
            return json.loads(subprocess.run(cmd,check=True,capture_output=True,text=True).stdout)
        graphs=read(FIXTURES)
        for case in graphs["cases"]:
            assert sha(ROOT/case)==graphs["hashes"][case]
            compare(run("reference",case),run("fused",case))
        save(out/"parity.json",dict(passed=True,files={case:graphs["hashes"][case] for case in graphs["cases"]},
                                    wheel=sha(wheel),source=sha(file)))
        costs=[]
        for case in graphs["cases"]:
            s={"reference":[],"fused":[]}
            for order in (list(s),list(reversed(s)),list(s)):
                for mode in order:s[mode].append(run(mode,case,True))
            costs.append(dict(case=case,times=s,gain=statistics.median(s["reference"])/statistics.median(s["fused"])))
        ratios=[c["gain"] for c in costs]
        save(out/"review.json",dict(medianSpeedup=statistics.median(ratios),minimumSpeedup=min(ratios),cases=costs,
             passed=min(ratios)>=1 and statistics.median(ratios)>=1.2))
        print(statistics.median(ratios),min(ratios))
    except BaseException as error:
        save(out/"failure.json",dict(error=repr(error),context=locals().get("case")))
        raise


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--native",type=Path)
    ap.add_argument("--case",type=Path)
    ap.add_argument("--timing",action="store_true")
    args=ap.parse_args()
    if args.native:
        print(json.dumps(probe(args.native,args.case,args.timing)))
    else:
        with compute_slot("joint traversal for modeled and strategic opponent types"):
            study()
