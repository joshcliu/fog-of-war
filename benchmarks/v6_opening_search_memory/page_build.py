"""Patch only the research worker and the input to v6's normal root reconstruction."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent


def build(parent,out):
    src=out/"sources"
    shutil.copytree(parent/"sources",src)
    shutil.copyfile(HERE/"reply_page.hpp",src/"reply_page.hpp")
    h=src/"search.hpp"
    s=replace(h.read_text(),"    size_t carried=0,", "    std::optional<std::vector<Root>> opening_harvest;\n    size_t carried=0,")
    s=replace(s,"auto next=harvest(ply(belief.states.at(0)),history);",
              "auto next=opening_harvest ? std::move(*opening_harvest) : harvest(ply(belief.states.at(0)),history);\n"
              "        opening_harvest.reset();")
    h.write_text(s)
    path=src/"brain.cpp"
    s=replace(path.read_text(),'#include "carry.hpp"','#include "reply_page.hpp"')
    s=replace(s,'bool empty=false;','bool empty=false;std::string page_index;')
    s=replace(s,'            size_t seq,count;', '''            if(line.rfind("LABPAGE ",0)==0){
                page_index=line.substr(8);std::cout<<"{\\\"armed\\\":true}"<<std::endl;continue;
            }
            size_t seq,count;''')
    s=replace(s,'                if(choice=="-" && !empty && now()<deadline){','''                std::string page_error;size_t page_nodes=0;double page_time=0.;
                if(seq==2 && !page_index.empty() && bot->side && bot->own_moves==1 &&
                   bot->search->generation==1 && !empty && !prefix && views.size()==2){
                    const double start=now(),cap=std::min(deadline,start+.5);
                    try{
                        std::ifstream index(page_index+"/lookup.txt");
                        std::string move,own,reply,name;
                        bool found=false;size_t index_row=0;
                        while(index>>move>>own>>reply>>name){
                            if(name!="reply-"+std::to_string(index_row++)+".tree")
                                throw std::runtime_error("invalid page name");
                            if(move!=actual || own!=views[0] || reply!=views[1])continue;
                            Recall staged_recall=bot->recall;
                            Search staging(true,staged_recall,bot->evaluators,bot->rng,bot->options.worlds);
                            auto loaded=opening_memory::read_page(staging,{move,own,reply},bot->history,
                                                                  page_index+"/"+name,cap);
                            check_time(cap);
                            std::swap(bot->recall,staged_recall);
                            bot->search->opening_harvest.emplace(std::move(loaded.roots));
                            bot->search->previous_value=loaded.previous;
                            page_nodes=loaded.nodes;found=true;break;
                        }
                        if(!found)throw std::runtime_error("no exact private reply");
                    }catch(const std::exception& e){page_error=e.what();}
                    page_time=now()-start;
                }
                if(choice=="-" && !empty && now()<deadline){''')
    s=replace(s,'                if(load_elapsed)', '''                if(page_time){
                    m.set("replyPageSeconds",page_time);m.set("replyPageNodes",page_nodes);
                    if(!page_error.empty())m.text("replyPageRejected",page_error);
                }
                if(load_elapsed)''')
    path.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",path,"-o",out/"brain"],check=True)
