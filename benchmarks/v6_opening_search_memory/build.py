from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(out):
    src = out / "sources"
    shutil.copytree(BASE, src)
    for item in (HERE / "carry.hpp", HERE / "probe.cpp",
                 HERE.parent / "v6_live_forks/snapshot.hpp", HERE.parent / "v6_forced_pairs/pair.hpp"):
        shutil.copy2(item, src / item.name)
    brain = src / "brain.cpp"
    cpp = replace(brain.read_text(), "int main(", '#include "carry.hpp"\n#include "snapshot.hpp"\n#include "pair.hpp"\nint main(')
    cpp = replace(cpp, "            size_t seq,count;", '''            if(line.rfind("LABSNAP ",0)==0){
                lab::snapshot(line.substr(8),bot.get(),fallback,empty);continue;
            }
            if(line.rfind("LABSTREAM ",0)==0){
                lab::future_stream(bot.get(),fallback,std::stoull(line.substr(10)));continue;
            }
            size_t seq,count;''')
    cpp = replace(cpp, "                if(!empty && now()<deadline){", '''                const bool opening=seq==1 && !prefix && !empty && opening_memory::initial_white(*bot);
                std::string opening_error;double load_elapsed=0.;
                if(opening){
                    if(const char* image=std::getenv("FOW_OPENING_TREE")){
                        double before=now();
                        try{
                            auto prepared=opening_memory::load(*bot,image,std::min(deadline,before+.5));
                            choice=prepared.move;m.set("preparedTreeNodes",prepared.nodes);
                        }catch(const std::exception& e){opening_error=e.what();}
                        load_elapsed=now()-before;
                    }
                }
                if(choice=="-" && !empty && now()<deadline){''')
    cpp = replace(cpp, "                if(prefix){", '''                if(load_elapsed) m.set("openingLoadSeconds",load_elapsed);
                if(!opening_error.empty()) m.text("openingRejected",opening_error);
                if(opening && choice!="-"){
                    if(const char* same_move=std::getenv("FOW_OPENING_CONTROL_MOVE")){
                        bool legal=false;
                        for(auto m:bot->search->actual->actions) legal|=uci(m)==same_move;
                        if(!legal)throw std::runtime_error("invalid controlled opening");
                        m.text("ordinaryOpeningChoice",choice);choice=same_move;
                    }
                }
                if(prefix){''')
    brain.write_text(cpp)
    for source, name in [(brain, "brain"), (src / "probe.cpp", "probe")]:
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(source), "-o", str(out / name)], check=True)
