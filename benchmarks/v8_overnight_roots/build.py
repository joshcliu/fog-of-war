"""Build the experimental worker from the hash-checked fast v7 source tree."""
import shutil
import subprocess
from pathlib import Path

from benchmarks.v7_fresh_grid import study as grid

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
MODES = ("native64","wide256","distinct256","random64","profiles64")
FLAG = "FOGITOS_ROOT_REPRESENTATIVES"


def build(plan,out):
    parent=ROOT/plan["previousStudy"]
    src=out/"sources"
    shutil.copytree(parent/"sources",src)
    assert {p.name:grid.engine.digest(p) for p in src.iterdir() if p.is_file()}==grid.field.read(parent/"build.json")["sources"]
    once=grid.engine.replace_once
    brain=src/"brain.cpp"
    brain.write_text(once(brain.read_text(),"opt.worlds=32;model=",'''opt.worlds=32;
            if (const char* name=std::getenv("FOGITOS_ROOT_REPRESENTATIVES")) {
                std::string mode(name);
                if (mode=="native64") opt.worlds=64;
                else if (mode=="wide256" || mode=="distinct256" || mode=="random64" || mode=="profiles64") opt.worlds=256;
                else throw std::runtime_error("Unknown root policy");
            }
            model='''))
    search=src/"search.hpp"
    body=once(search.read_text(),"    size_t carried=0,",'''
    const std::string rep_mode=std::getenv("FOGITOS_ROOT_REPRESENTATIVES")?std::getenv("FOGITOS_ROOT_REPRESENTATIVES"):"default";
    size_t scouted_fresh=0, distinct_carried=0, requested_fresh=0;
    double projection_seconds=0., projection_error=0.;
    bool projection_expired=false,projection_abstained=false;
    size_t carried=0,''')
    anchor="    void construct(const Pool& belief,Hist history) {"
    body=once(body,anchor,(HERE/"profiles.inc").read_text()+"\n"+anchor)
    body=once(body,"size_t wanted=goal>in_actual?goal-in_actual:0;",'''distinct_carried=represented.size();
        const size_t covered=rep_mode=="distinct256"?distinct_carried:in_actual;
        size_t wanted=goal>covered?goal-covered:0;
        requested_fresh=wanted;''')
    anchor="actual=infos.at({me,history});"
    body=once(body,anchor,anchor+"\n        select_fresh_representatives(carried,rep_mode);")
    anchor='        m.set("mixedActions",'
    search.write_text(once(body,anchor,'''
        m.text("representativeMode",rep_mode);m.set("rootTarget",min_worlds);
        m.set("scoutedFresh",scouted_fresh);m.set("distinctCarry",distinct_carried);m.set("requestedFresh",requested_fresh);
        m.set("projectionSeconds",projection_seconds);m.set("meanProfileDistance",projection_error);
        m.flag("projectionExpired",projection_expired);m.flag("projectionAbstained",projection_abstained);
''' + (ROOT/"benchmarks/v7_fresh_grid/depth_metrics.inc").read_text() + anchor))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    return dict(brain=grid.engine.digest(out/"brain"),sources={p.name:grid.engine.digest(p) for p in src.iterdir() if p.is_file()})
