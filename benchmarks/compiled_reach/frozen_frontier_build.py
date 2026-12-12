"""Isolated Mac build of the saturation-only research player."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from textwrap import indent
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.wide_build import WORK as BASE,sha
from benchmarks.opponent_slip.native import replace
from benchmarks.submission_composition.study import save

NAME="frozen-frontier-live-mac-2026-11-17-v1"
WORK=ROOT/".build"/NAME
OUT=ROOT/"results"/NAME
METHODS=Path(__file__).with_name("frozen_frontier.rs.inc")


def native(source):
    # Restore the full tree before outside callers mutate its topology or
    # carry it into a new solve. The research actor also restores in finally.
    source=source.replace("        self.reach_schedule = None;", "        self.restore_frontier_dominance();\n        self.reach_schedule = None;")
    source=replace(source,"    reach_schedule: Option<ReachSchedule>,","    saved_frontier_edges: Vec<(usize,Vec<u32>,Vec<u32>)>,\n    reach_schedule: Option<ReachSchedule>,")
    source=replace(source,"            reach_schedule: None,","            saved_frontier_edges: Vec::new(),\n            reach_schedule: None,")
    return replace(source,"    fn equilibrium_pass_reach_weighted(",METHODS.read_text()+"    fn equilibrium_pass_reach_weighted(")


def controller(original):
    before,after=original.split("def solve_multiroot_rust_tree(",1)
    start=after.index("    for t in range(iterations):")
    end=after.index("    return _bounded_readout()\n",start)+len("    return _bounded_readout()\n")
    loop=after[start:end]
    gate="""        if (raw_frontier is not None and not mask_checked and
                getattr(_bounded.CURRENT, "growth_frozen", False)):
            mask_checked=True
            _bounded.CURRENT.frontier_removed=eng.freeze_frontier_dominance(root_ids,persp_white)
"""
    loop=replace(loop,"        _t0 = time.monotonic_ns()\n        if _iterative_gadget:",gate+"        _t0 = time.monotonic_ns()\n        if _iterative_gadget:")
    pre="""    raw_frontier = (getattr(eng,"engine",eng) if _bounded.active() and
                    getattr(_bounded,"ENABLE_FRONTIER_DOMINANCE",False) else None)
    mask_checked=False
    try:
"""
    post="""    finally:
        if raw_frontier is not None and mask_checked:
            # Bypass the deadline checker for cleanup, including BudgetExpired.
            raw_frontier.restore_frontier_dominance()
"""
    result=before+"def solve_multiroot_rust_tree("+after[:start]+pre+indent(loop,"    ")+post+after[end:]
    compile(result,"gt_cfr.py","exec")
    return result


def build():
    assert sha(BASE/"fast-crate/src/lib.rs")=="6c9a2d3d336511ea7ab167c742de0186175961db63ef6d006f471da322564c6e"
    WORK.mkdir();OUT.mkdir()
    shutil.copytree(BASE/"fast-crate",WORK/"crate",ignore=shutil.ignore_patterns("target"))
    shutil.copytree(BASE/"refinement",WORK/"refinement")
    src=WORK/"crate/src/lib.rs"
    src.write_text(native(src.read_text()))
    solver=WORK/"refinement/src/fow_chess/cfr/gt_cfr.py"
    solver.write_text(controller(solver.read_text()))
    env=dict(os.environ,CARGO_BUILD_JOBS="4",CARGO_TARGET_DIR=str(WORK/"target"),PYO3_PYTHON=sys.executable)
    py=Path(sys.executable)
    with (OUT/"build.log").open("x") as log:
        subprocess.run([py.parent/"maturin","build","--offline","--locked","--release","--interpreter",py,"--out",WORK/"wheels"],
                       cwd=WORK/"crate",env=env,check=True,timeout=450,stdout=log,stderr=subprocess.STDOUT)
    wheel,=(WORK/"wheels").glob("*.whl")
    with ZipFile(wheel) as z:z.extractall(WORK/"native")
    lib,=(WORK/"native/fow_rust").glob("*.so")
    save(OUT/"build.json",dict(crate=sha(src),solver=sha(solver),binary=sha(lib),parent=sha(BASE/"fast-crate/src/lib.rs"),
                               protocol=sha(ROOT/"benchmarks/plans"/(NAME+".json"))))

if __name__=="__main__":
    build()
