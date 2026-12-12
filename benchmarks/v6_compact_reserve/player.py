"""Build the opt-in packed recovery worker from the submitted v6 source tree."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent


def build(base,out):
    src=out/"sources"
    shutil.copytree(base,src);shutil.copyfile(HERE/"packed.hpp",src/"packed.hpp")
    path=src/"belief.cpp";s=path.read_text()
    s=replace(s,"struct Pool {",'#include "packed.hpp"\nstruct Pool {')
    s=replace(s,"    std::vector<State> spare_boards;",'''    std::vector<State> spare_boards;
    std::vector<PackedBoard> cold;
    bool packed_updates=false, cold_anchor=false;
    size_t root_count() const {return cold_anchor?cold.size():states.size();}
    State root_at(size_t i) const {return cold_anchor?cold.at(i).board():states.at(i);}''')
    start=s.index("int fb_observe(");end=s.index("int fb_move(")
    ordinary=s[start:end]
    cold=replace(ordinary,"int fb_observe(","static int packed_observe(")
    cold=replace(cold,"CompatibleSample sample{","PackedSample sample{")
    cold=replace(cold,"std::vector<State> extra;","std::vector<PackedBoard> extra;")
    cold=replace(cold,"committed.push_back(entry.board)","committed.push_back(entry.key.board())")
    cold=replace(cold,"extra.push_back(entry.board)","extra.push_back(entry.key)")
    cold=replace(cold,"pool.spare_boards.swap(extra)","pool.cold.swap(extra)")
    ordinary=replace(ordinary,"    try {","    if(pool.packed_updates)return packed_observe(p,view,seconds);\n    try {")
    path.write_text(s[:start]+cold+ordinary+s[end:])
    path=src/"deep.hpp";s=path.read_text().replace("p.states.empty()","(p.root_count()==0)").replace("p.states.size()","p.root_count()")
    path.write_text(replace(s,"p.states[index]","p.root_at(index)"))
    path=src/"reserve.hpp";s=replace(path.read_text(),"anchor.states.swap(live.spare_boards);",'''anchor.states.swap(live.spare_boards);
        anchor.cold.clear();anchor.cold.swap(live.cold);anchor.cold_anchor=live.packed_updates;''')
    path.write_text(replace(s,"if(!anchor.states.empty())","if(anchor.root_count())"))
    path=src/"adaptive.hpp";path.write_text(replace(path.read_text(),"spare->anchor.states.size()","spare->anchor.root_count()"))
    path=src/"brain.cpp";s=replace(path.read_text(),"if(bot->spare)bot->belief.spare_limit=opt.overflow_sample;",'''if(bot->spare){
                const char* setting=std::getenv("FOGITOS_PACKED_RESERVE");
                bot->belief.packed_updates=setting && std::string(setting)=="1";
                bot->belief.spare_limit=bot->belief.packed_updates?491520:opt.overflow_sample;
            }''')
    path.write_text(replace(s,"!bot->spare->anchor.states.empty()","bot->spare->anchor.root_count()>0"))
    subprocess.run(["c++","-O3","-pthread","-std=c++17",path,"-o",out/"brain"],check=True)
    shutil.copyfile(HERE/"recover.cpp",src/"cold_contract.cpp")
    subprocess.run(["c++","-O3","-pthread","-std=c++17",src/"cold_contract.cpp","-o",out/"recover"],check=True)
