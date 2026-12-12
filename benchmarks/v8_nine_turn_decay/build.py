"""Generate a research worker from the archived, hash-checked opening census."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v8_opening_census import build as parent

HERE = Path(__file__).resolve().parent
ROOT = parent.ROOT
replace = parent.replace


def generate(plan, source):
    parent.generate(plan, source)
    shutil.copyfile(HERE / "schedule.hpp", source / "schedule.hpp")
    brain = source / "brain.cpp"
    code = replace(brain.read_text(), "        bool empty=false;", """
        const BoardSchedule schedule = read_board_schedule();
        size_t openingAnchor = 0, anchorTurn = 0;
        bool empty=false;""")
    anchor = "                if(!empty && now()<deadline){\n                    try{"
    code = replace(code, anchor, """                if(schedule!=BoardSchedule::off && seq<=9 && current){
                    openingAnchor=current;
                    anchorTurn=seq;
                }
""" + anchor)
    code = replace(code, "                        if(bot->search->opening_active)", """
                        bot->search->scheduled = schedule!=BoardSchedule::off && !rounds && opening_mode=="prepared";
                        if(bot->search->scheduled){
                            bot->search->opening_active=seq<=9;
                            bot->search->boardGoal=board_goal(schedule,seq,openingAnchor,current);
                            bot->search->anchorBoards=openingAnchor;
                            bot->search->anchorTurn=anchorTurn;
                        }
                        if(bot->search->opening_active && seq<=grants.size())""")
    brain.write_text(code)

    header = source / "search.hpp"
    code = '#include "schedule.hpp"\n' + header.read_text()
    code = replace(code, '#include "census.inc"', '''bool scheduled=false;
    size_t boardGoal=0, anchorBoards=0, anchorTurn=0, coveredBefore=0;
#include "census.inc"''')
    code = replace(code, "const bool census=opening_active && branch_policy;",
                   "const bool census=scheduled || (opening_active && branch_policy);")
    code = replace(code, "study_clock && own_turn<=9", "study_clock && (scheduled || own_turn<=9)")
    code = replace(code, 'if(opening_active && branch_policy) census_metrics(m);', '''
            if(scheduled || (opening_active && branch_policy)) census_metrics(m);
            if(scheduled){
                m.set("rootTarget",boardGoal);
                m.set("scheduleCoveredBefore",coveredBefore);
                m.set("scheduleAnchor",anchorBoards);
                m.set("scheduleAnchorTurn",anchorTurn);
            }''')
    header.write_text(code)

    inc = source / "census.inc"
    code = replace(inc.read_text(), "    requested_roots=missing.size();\n    std::shuffle(missing.begin(),missing.end(),rng);", """
    coveredBefore=census_covered;
    const size_t target=scheduled ? boardGoal : belief.states.size();
    requested_roots=target>coveredBefore ? target-coveredBefore : 0;
    if(requested_roots==missing.size()){
        std::shuffle(missing.begin(),missing.end(),rng);
    }else{
        // A random permutation prefix draws distinct new boards uniformly.
        for(size_t i=0;i<requested_roots;++i){
            if((i & 1023)==0)check_time(hard_deadline);
            size_t j=std::uniform_int_distribution<size_t>(i,missing.size()-1)(rng);
            std::swap(missing[i],missing[j]);
        }
        missing.resize(requested_roots);
    }""")
    inc.write_text(code)


def build(plan, out):
    source = out / 'sources'
    generate(plan, source)
    subprocess.run(['c++', '-std=c++17', '-O3', '-pthread', source/'brain.cpp', '-o', out/'brain'], check=True)
    digest = parent.wide.grid.engine.digest
    return dict(brain=digest(out/'brain'), sources={p.name:digest(p) for p in source.iterdir() if p.is_file()})
