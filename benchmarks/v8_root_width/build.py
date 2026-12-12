"""Apply the two opt-in root settings to the archived fast v7 sources."""
import shutil
import subprocess
from pathlib import Path

from benchmarks.v7_fresh_grid import study as grid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TARGET = "FOGITOS_TARGET_256"
EXTRA = "FOGITOS_ADD_128"
WINDOW = "FOGITOS_FRESH_GROWTH"


def build(plan, out):
    parent = ROOT / plan["previousStudy"]
    source = out / "sources"
    shutil.copytree(parent / "sources", source)
    actual = {p.name: grid.engine.digest(p) for p in source.iterdir() if p.is_file()}
    assert actual == grid.field.read(parent / "build.json")["sources"]
    brain = source / "brain.cpp"
    search = source / "search.hpp"
    replace = grid.engine.replace_once
    brain.write_text(replace(brain.read_text(), "opt.worlds=32;model=",
        'opt.worlds=(std::getenv("FOGITOS_TARGET_256") && std::string(std::getenv("FOGITOS_TARGET_256"))=="1") ? 256 : 32;model='))
    code = replace(search.read_text(), "    size_t carried=0,", '''
    const size_t extra_roots = std::getenv("FOGITOS_ADD_128") && std::string(std::getenv("FOGITOS_ADD_128"))=="1" ? 128 : 0;
    size_t requested_roots=0, distinct_carried=0;
    size_t carried=0,''')
    anchor = "size_t wanted=goal>in_actual?goal-in_actual:0;"
    code = replace(code, anchor, anchor + '''
        distinct_carried = represented.size();
        if (extra_roots) {
            bool unseen = wanted || represented.size() < belief.states.size();
            // A carried board can be outside a compressed belief. Equal sizes do
            // not establish that all compatible boards are already represented.
            if (!unseen) {
                for (size_t i=0; i<belief.states.size(); ++i) {
                    if ((i & 1023)==0) check_time(hard_deadline);
                    if (accept(i)) { unseen=true; break; }
                }
            }
            if (unseen) wanted=std::min(belief.states.size(), wanted+extra_roots);
        }
        requested_roots=wanted;''')
    anchor = 'm.set("freshWorlds",fresh_roots);'
    code = replace(code, anchor, anchor + '''
        m.set("rootTarget",min_worlds);m.set("extraRootBudget",extra_roots);
        m.set("requestedFresh",requested_roots);m.set("distinctCarried",distinct_carried);''')
    anchor = '        m.set("mixedActions",'
    code = replace(code, "double loop_end=std::min(constructed+seconds,deadline),half=constructed+seconds/2;",
                   (ROOT/"benchmarks/v7_fresh_growth/window.inc").read_text())
    code = replace(code, "std::optional<bool> explorer={}) {",
                   "std::optional<bool> explorer={}, uint64_t* published=nullptr) {")
    code = replace(code, "if(expand(node,evaluator)&&biased){", """const bool added=expand(node,evaluator);
        if (added && published) ++*published;
        if (added && biased){""")
    code = replace(code, "std::vector<std::thread> workers;",
                   "std::vector<uint64_t> late(evaluators.size(),0);std::vector<std::thread> workers;")
    code = replace(code, "while(!stop&&now()<loop_end){", """while(!stop){
                            double admitted=now();
                            if(admitted>=workerEnd)break;
                            auto* counter=admitted>=ordinaryEnd ? &late[worker] : nullptr;""")
    code = replace(code, "expand_once(*engine,random,exploring);", "expand_once(*engine,random,exploring,counter);")
    code = replace(code, "else expand_once(*engine,random);", "else expand_once(*engine,random,{},counter);")
    timing = '''        m.text("growthMode",growthMode);m.set("growthGrant",grant);
        m.set("growthNodes",std::accumulate(late.begin(),late.end(),uint64_t(0)));
'''
    search.write_text(replace(code, anchor, timing + (ROOT/"benchmarks/v7_fresh_grid/depth_metrics.inc").read_text() + anchor))
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", source/"brain.cpp", "-o", out/"brain"], check=True)
    return dict(brain=grid.engine.digest(out/"brain"), parent=plan["previousStudy"],
                sources={p.name:grid.engine.digest(p) for p in source.iterdir() if p.is_file()})
