"""Add read-only speculative products to a copy of the submitted native source."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).parent


def build(out, source):
    src=out/"sources"
    shutil.copytree(source,src)
    shutil.copyfile(HERE/"menus.hpp",src/"menus.hpp")
    shutil.copyfile(HERE/"planner.inc",src/"planner.inc")
    p=src/"search.hpp"
    s=replace(p.read_text(),"class Search {", '#include "menus.hpp"\nclass Search {')
    s=replace(s,"    bool me;","    bool me;\n"+(src/"planner.inc").read_text())
    s=replace(s,"            list=actions(node->board);",'''            const PreparedMenu* prepared_menu=nullptr;
            if(lookup_arm>=0){
                ++menu_queries;
                auto& bank=menu_banks.at(lookup_arm);
                auto it=bank.find(node->board);
                if(it!=bank.end()){
                    prepared_menu=&it->second;++menu_hits;
                    if(phase=="root-evaluation")++construction_hits;
                }
            }
            list=prepared_menu?prepared_menu->moves:actions(node->board);''')
    s=replace(s,"                for(auto move:list){\n                    State board=::apply(node->board,move);",
              '''                for(size_t mi=0;mi<list.size();++mi){
                    auto move=list[mi];
                    State board=prepared_menu?prepared_menu->children[mi] : ::apply(node->board,move);''')
    s=replace(s,'recall.append(histories[side],"o:"+observation(board,side))',
              'recall.append(histories[side],"o:"+(prepared_menu?prepared_menu->views[mi][side]:observation(board,side)))')
    p.write_text(s)
    p=src/"brain.cpp"
    s=replace(p.read_text(),'        bool empty=false;', '        int measured_arm=-2;\n        bool empty=false;')
    s=replace(s,'            size_t seq,count;', '''            if(line.rfind("CACHEPLAN ",0)==0){
                int arm,n;double budget;std::string action;
                std::istringstream cmd(line.substr(10));
                if(!(cmd>>arm>>action>>budget>>n) || !bot || n<0 || n>6)throw std::runtime_error("invalid plan");
                std::vector<Search::PathForecast> paths(n);
                for(auto& p:paths)if(!(cmd>>p.chance>>p.middle>>p.next>>p.action>>p.third>>p.fourth) ||
                    p.chance<0 || p.chance>1)throw std::runtime_error("bad private path");
                auto m=bot->search->forecast_prepare(arm,action,bot->history,paths,budget);
                std::cout<<m.json()<<std::endl;continue;
            }
            if(line.rfind("CACHEMEASURE ",0)==0){
                measured_arm=std::stoi(line.substr(13));
                if(measured_arm< -1 || measured_arm>3 || !bot)throw std::runtime_error("invalid measurement");
                std::cout<<"{\\"armed\\":true}"<<std::endl;continue;
            }
            size_t seq,count;''')
    s=replace(s,'                        int rounds=prefix?4:opt.rounds;',
             '''                        int rounds=prefix?4:opt.rounds;
                        if(measured_arm>=-1){
                            rounds=24;
                            bot->search->lookup_arm=measured_arm;
                            bot->search->menu_hits=0;bot->search->menu_queries=0;bot->search->construction_hits=0;
                        }''')
    s=replace(s,'            m.set("seq",seq);','''            if(measured_arm>=-1 && bot){
                m.set("menuHits",bot->search->menu_hits);m.set("menuQueries",bot->search->menu_queries);
                m.set("constructionHits",bot->search->construction_hits);
                bot->search->lookup_arm=-1;measured_arm=-2;
            }
            m.set("seq",seq);''')
    p.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",p,"-o",out/"brain"],check=True)
    return {f.name:sha256(f.read_bytes()).hexdigest() for f in [out/"brain",src/"search.hpp",p,src/"menus.hpp",src/"planner.inc"]}
