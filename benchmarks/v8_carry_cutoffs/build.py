"""Generate a separate opt-in build on the unchanged bank taper."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v8_opening_taper import build as taper

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
replace=taper.replace


def generate(plan,src):
    taper.generate(plan,src)
    shutil.copyfile(HERE/"limits.inc",src/"limits.inc")
    f=src/"taper.inc"
    text=replace(f.read_text(),"    root_stop = start + root_allowance;",'''    if(admission.enabled && admission.seconds)
        root_allowance=std::min(root_allowance,static_cast<double>(admission.seconds));
    board_limit_reached=false; prior_compatible_boards=0;
    root_stop = start + root_allowance;''')
    f.write_text('#include "limits.inc"\n'+text)
    f=src/"search.hpp"
    text=replace(f.read_text(),"        auto next=harvest(ply(belief.states.at(0)),history);",'''        auto next=harvest(ply(belief.states.at(0)),history);
        if(admission.enabled && bank_taper){
            eligible_old_paths=next.size();
            if(!admission.keep_tree)next.clear();
        }''')
    anchor='                m.set("taperBank",spendable);'
    f.write_text(replace(text,anchor,'''                if(admission.enabled){
                    m.set("widthTimeCap",admission.seconds);m.set("widthBoardCap",admission.boards);
                    m.flag("keepSubtrees",admission.keep_tree);m.set("eligibleOldPaths",eligible_old_paths);
                    m.set("compatibleBeforeRefill",prior_compatible_boards);m.flag("widthStop",board_limit_reached);
                }
'''+anchor))
    f=src/"census.inc"
    text=replace(f.read_text(),"    requested_roots=missing.size();","    prior_compatible_boards=census_covered;\n    requested_roots=missing.size();")
    anchor='        if(bank_taper && census_covered && now()>=root_stop){taper_stopped=true;break;}'
    f.write_text(replace(text,anchor,'''        if(admission.enabled && bank_taper && admission.boards && census_covered>=admission.boards){
            board_limit_reached=true;
            taper_stopped=now()>=root_stop;
            break;
        }
'''+anchor))


def build(plan,out):
    src=out/"sources"
    generate(plan,src)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    digest=taper.census.wide.grid.engine.digest
    return dict(brain=digest(out/"brain"), sources={f.name:digest(f) for f in src.iterdir() if f.is_file()})
