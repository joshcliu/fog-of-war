"""Build the two-panel experiment from an untouched copy of released sources."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent

def build(out):
    src=out/"sources"
    shutil.copytree(BASE,src)
    shutil.copy2(HERE/"panels.hpp",src/"panels.hpp")
    header=src/"search.hpp"
    text=replace(header.read_text(),"    bool paper_v2=false;","    bool paper_v2=false;\n    int fixed_settling=10;")
    header.write_text(replace(text,"rounds?10:100000","rounds?fixed_settling:100000"))
    f=src/"brain.cpp"
    text=replace(f.read_text(),'#include "adaptive.hpp"','#include "adaptive.hpp"\n#include "panels.hpp"')
    text=replace(text,"        bool empty=false;",'''        std::unique_ptr<Panels> panels;
        if(bot && role=="candidate"){
            if(const char* mode=std::getenv("FOW_PANEL_SEARCH")){
                std::string m=mode;
                if(m!="primary" && m!="consensus")throw std::runtime_error("Invalid panel mode");
                panels=std::make_unique<Panels>(*bot,m=="consensus");
            }
        }
        bool empty=false;''')
    text=replace(text,'            if(actual!="-"){','''            if(actual!="-"){
                if(panels)panels->event("a:"+actual);''')
    text=replace(text,'                    bot->spare->record(false,v);','''                    if(panels)panels->event("o:"+v);
                    bot->spare->record(false,v);''')
    text=replace(text,'bot->reset_search();bot->search->generation=gen;', 'bot->reset_search();bot->search->generation=gen;if(panels)panels->reset();')
    old='''auto result=bot->search->solve(bot->belief,bot->history,std::min(1.,std::max(.01,(bank-elapsed-.5)/2)),
                                                      rounds,!rounds,deadline);'''
    text=replace(text,old,'''double seconds=std::min(1.,std::max(.01,(bank-elapsed-.5)/2));
                        auto result=panels?panels->solve(seconds,rounds,deadline):
                            bot->search->solve(bot->belief,bot->history,seconds,rounds,!rounds,deadline);''')
    text=replace(text,"}catch(const Deadline&){bot->reset_search();}", "}catch(const Deadline&){if(!panels)bot->reset_search();}")
    text=replace(text,'bot->record_move(parse_move(forced));choice=forced;', 'bot->record_move(parse_move(forced));if(panels)panels->event("a:"+forced);choice=forced;')
    f.write_text(text)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",f,"-o",out/"brain"],check=True)

