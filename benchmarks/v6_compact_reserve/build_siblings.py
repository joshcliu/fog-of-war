"""Build an opt-in v6 recovery candidate using the identical packed player sources."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    src = out / "sources"
    shutil.copytree(base, src)
    shutil.copyfile(HERE / "sibling_recovery.inc", src / "sibling_recovery.inc")
    shutil.copyfile(HERE / "sibling_probe.cpp", src / "sibling_probe.cpp")
    deep = src / "deep.hpp"
    s = replace(deep.read_text(), "    struct Op {", "    enum class Visit { independent, keep_path, same_parent };\n    struct Op {")
    s = replace(s, "size_t limit,uint64_t units=UINT64_MAX){",
                "size_t limit,uint64_t units=UINT64_MAX,Visit visit=Visit::independent){")
    s = replace(s, "if(roots_seen==p.root_count())break;",
                "if(visit==Visit::same_parent || roots_seen==p.root_count())break;")
    s = replace(s, "path.clear();continue;", """if(visit==Visit::independent) path.clear();
                else path.pop_back();
                continue;""")
    deep.write_text(s)
    reserve = src / "reserve.hpp"
    s = replace(reserve.read_text(), "    bool restore(Pool& live,double bank){",
                '#include "sibling_recovery.inc"\n    bool restore(Pool& live,double bank){\n        sibling_count=0; sibling_seconds=0.;')
    s = replace(s, "auto boards=cursor.find(anchor,*this,deadline,1);",
                """const bool split=sibling_mode && live.packed_updates;
        auto boards=split ? recover_with_siblings(deadline) : cursor.find(anchor,*this,deadline,1);""")
    reserve.write_text(replace(s, "if(!boards.empty()){", "if(!split && !boards.empty()){"))
    adaptive = src / "adaptive.hpp"
    s = replace(adaptive.read_text(), '            last_metrics.set("lastReserveBoards",spare->last_count);',
                '''            last_metrics.set("lastReserveBoards",spare->last_count);
            if (spare->sibling_mode) {
                last_metrics.set("lastReserveSiblings",spare->sibling_count);
                last_metrics.set("lastReserveSiblingSeconds",spare->sibling_seconds);
            }''')
    adaptive.write_text(s)
    for source, name in (("brain.cpp", "brain"), ("sibling_probe.cpp", "probe")):
        subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/source, "-o", out/name], check=True)
