"""Extend the frozen opening-census source without changing the submitted actor."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v8_opening_census import build as census

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
replace = census.replace


def generate(plan, out):
    census.generate(plan,out)
    shutil.copyfile(HERE/"taper.inc",out/"taper.inc")
    search = out/"search.hpp"
    s = replace(search.read_text(),'#include "census.inc"','#include "taper.inc"\n#include "census.inc"')
    s = replace(s, "const bool census=opening_active && branch_policy;",
                   "const bool census=opening_active && branch_policy && (!bank_taper || taper_census);")
    s = replace(s, "study_clock && own_turn<=9", "study_clock && (trace_returns || own_turn<=9)")
    s = replace(s, "        construct(belief,history);",
                   "        if(bank_taper)plan_taper(belief.states.size(),start);\n        construct(belief,history);")
    s = replace(s,"window_end=std::min(constructed+4.,deadline-.25);",
        """window_end=std::min(constructed+(bank_taper?
            std::min(refinement,.45*std::max(0.,deadline-constructed)):4.),deadline-.25);""")
    s = replace(s,"branch_policy ? .60 : 0.;","branch_policy ? (bank_taper ? prep : .60) : 0.;")
    s = replace(s,"            if(opening_active && branch_policy) census_metrics(m);",
        """            if(opening_active && branch_policy) census_metrics(m);
            if(bank_taper){
                m.flag("taperCensus",taper_census);m.flag("taperSoftStop",taper_stopped);
                m.set("taperBank",spendable);m.set("taperRootSeconds",root_allowance);
                m.set("taperRefinement",std::max(0.,window_end-constructed));
                m.set("taperRootUnit",seconds_per_board);
            }""")
    search.write_text(s)
    inc=out/"census.inc"
    s=replace(inc.read_text(),"    for(auto index:missing){",
        """    const double expansion_start=now();
    size_t completed=0;
    for(auto index:missing){
        if(bank_taper && census_covered && now()>=root_stop){taper_stopped=true;break;}""")
    s=replace(s,"        ++census_covered;\n    }","""        ++census_covered;
        ++completed;
    }
    if(bank_taper && completed)
        seconds_per_board=.5*seconds_per_board+.5*std::max(.00001,(now()-expansion_start)/completed);""")
    inc.write_text(s)
    brain=out/"brain.cpp"
    s=replace(brain.read_text(),"        Fallback fallback",'''        const bool taper=std::getenv("FOGITOS_BANK_TAPER") &&
            std::string(std::getenv("FOGITOS_BANK_TAPER"))=="1";
        const bool trace_returns=std::getenv("FOGITOS_TRACE_RETURNS") &&
            std::string(std::getenv("FOGITOS_TRACE_RETURNS"))=="1";
        Fallback fallback''')
    s=replace(s,'                        bot->search->opening_active=opening_mode!="off" && seq>=1 && seq<=8 && !rounds;',
        '''                        bot->search->bank_taper=taper && !rounds && opening_mode=="prepared";
                        bot->search->trace_returns=trace_returns;
                        bot->search->spendable=std::max(0.,std::min(bank-elapsed,deadline-now()));
                        bot->search->opening_active=opening_mode!="off" && !rounds &&
                            (bot->search->bank_taper || (seq>=1 && seq<=8));''')
    s=replace(s,"if(bot->search->opening_active)\n                            bot->search->paired_opening_seconds",
        "if(bot->search->opening_active && !bot->search->bank_taper)\n                            bot->search->paired_opening_seconds")
    brain.write_text(s)


def build(plan,out):
    src=out/"sources"
    generate(plan,src)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    digest=census.wide.grid.engine.digest
    return dict(brain=digest(out/"brain"),sources={f.name:digest(f) for f in src.iterdir() if f.is_file()})
