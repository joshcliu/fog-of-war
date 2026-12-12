"""Build the eight-turn census in a new, hash-checked copy of the previous actor."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v8_opening_reply_carry.build import ROOT, replace, wide

HERE=Path(__file__).resolve().parent

def generate(plan,dest):
    parent=ROOT/plan["censusSources"]
    shutil.copytree(parent,dest)
    for f in dest.iterdir():
        if f.is_file():
            assert wide.grid.engine.digest(f)==plan["remoteHashes"][str((parent/f.name).relative_to(ROOT))]
    shutil.copy2(HERE/"census.inc",dest/"census.inc")
    header=dest/"search.hpp"
    s=header.read_text()
    s=replace(s,'#include "opening.inc"','#include "opening.inc"\n#include "census.inc"')
    s=replace(s,"own_turn<=11","own_turn<=9")
    s=replace(s,"        generation++;","""        const bool census=opening_active && branch_policy;
        census_target=census ? belief.states.size() : 0;
        census_covered=0; census_memory_stop=false;
        generation++;""")
    s=replace(s,"wanted=opening_refill(belief,represented,wanted);","if(census) wanted=0;")
    s=replace(s,"if(next.empty())throw","if(!census && next.empty())throw")
    s=replace(s,"        actual=infos.at({me,history});","""        if(census)add_compatible_roots(belief,history,represented);
        actual=infos.at({me,history});""")
    s=replace(s,"window_end=std::min(start+4.,deadline-.25);","window_end=std::min(start+paired_opening_seconds,deadline-.25);")
    s=replace(s,"double constructed=now();step=0;","""double constructed=now();
        if(opening_active && branch_policy)window_end=std::min(constructed+4.,deadline-.25);
        step=0;""")
    s=replace(s,'m.flag("openingActive",opening_active);','''m.flag("openingActive",opening_active);
            if(opening_active && branch_policy) census_metrics(m);
            if(opening_active)m.set("postConstructionBank",std::max(0.,deadline-constructed));''')
    header.write_text('#include <sys/resource.h>\n#include <unistd.h>\n#include <fstream>\n'+s)
    brain=dest/"brain.cpp"
    s=brain.read_text()
    s=replace(s,"        Fallback fallback",'''        std::array<double,8> grants;
        grants.fill(4.);
        if(const char* schedule=std::getenv("FOGITOS_OPENING_GRANTS")){
            std::istringstream input(schedule);
            for(double& grant:grants)
                if(!(input>>grant) || !std::isfinite(grant) || grant<0.)
                    throw std::runtime_error("Invalid paired opening time");
            std::string extra;
            if(input>>extra)throw std::runtime_error("Extra opening time");
        }
        Fallback fallback''')
    s=replace(s,'opening_mode!="off" && seq<=10 && !rounds && bank>=40.\n                            && deadline-now()>=4.25;',
        '''opening_mode!="off" && seq>=1 && seq<=8 && !rounds;
                        if(bot->search->opening_active)
                            bot->search->paired_opening_seconds=std::max(0.,grants[seq-1]-elapsed);''')
    s=replace(s,"}catch(const Deadline&){bot->reset_search();}",''' }catch(const Deadline&){
                        if(bot->search->opening_active && bot->search->branch_policy){
                            bot->search->census_metrics(m);m.flag("openingDeadline",true);
                        }
                        bot->reset_search();
                    }''')
    brain.write_text(s)

def build(plan,out):
    src=out/"sources"
    generate(plan,src)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    digest=wide.grid.engine.digest
    return dict(brain=digest(out/"brain"),sources={f.name:digest(f) for f in src.iterdir() if f.is_file()})
