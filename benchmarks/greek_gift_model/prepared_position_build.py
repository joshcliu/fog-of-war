"""Add a full-menu private opening prior to a copy of the released solver."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    src = out / "sources"
    shutil.copytree(base, src)
    brain = src / "brain.cpp"
    h = src / "search.hpp"
    code = replace(h.read_text(), "    bool me;", """    const std::map<std::string,double>* opening_values=nullptr;
    bool export_opening=false;
    double apply_opening(Hist history) {
        if(!opening_values)return 0.;
        if(opening_values->size()!=actual->actions.size())throw std::runtime_error("opening menu size mismatch");
        Vec values;
        for(auto action:actual->actions)values.push_back(opening_values->at(uci(action)));
        double mass=0.;
        for(auto& g:groups)for(size_t i=0;i<g.roots.size();++i)
            if(g.roots[i].node->histories[me]==history)mass+=g.reach*g.chance[i];
        if(mass>0.){
            for(auto& value:values)value*=8.*mass;
            actual->rm.observe(values);
        }
        return mass;
    }
    bool me;""")
    code = replace(code, 'phase="solve";double constructed=now();',
                   'phase="solve";double opening_mass=apply_opening(history);double constructed=now();')
    code = replace(code, "        Metrics strategy;", """        if(opening_values)m.set("openingReach",opening_mass);
        if(export_opening){
            Metrics values;
            for(size_t i=0;i<actual->actions.size();++i)values.set(uci(actual->actions[i]),actual->utilities[i]);
            m.fields["openingActionValues"]=values.json();
        }
        Metrics strategy;""")
    h.write_text(code)
    code = replace(brain.read_text(), '#include "belief.cpp"', '#include <fstream>\n#include "belief.cpp"')
    marker = "        bool empty=false;"
    code = replace(code, marker, """        std::map<std::string,std::map<std::string,double>> book;
        std::string opening_history=side?"w":"b";
        const char* table=std::getenv("FOGITOS_PREPARED_POSITIONS");
        const bool tracing=role=="candidate" && std::getenv("FOGITOS_EXPORT_OPENING");
        if(role=="candidate" && table){
            std::ifstream input(table);
            std::string key,move;
            double value;
            while(input>>key>>move>>value){
                if(!std::isfinite(value) || !book[key].emplace(move,value).second)
                    throw std::runtime_error("invalid opening prior");
            }
            if(!input.eof() || book.empty())throw std::runtime_error("missing opening prior");
        }
""" + marker)
    marker = "            Metrics m;std::string choice"
    code = replace(code, marker, """            if(!book.empty() && seq<=5){
                if(actual!="-")opening_history+="|m"+actual;
                for(auto& observation:views)opening_history+="|v"+observation;
            }
""" + marker)
    marker = "                        auto result=bot->search->solve"
    code = replace(code, marker, """                        auto prepared=seq<=5?book.find(opening_history):book.end();
                        bot->search->opening_values=prepared!=book.end()?&prepared->second:nullptr;
                        bot->search->export_opening=tracing;
""" + marker)
    brain.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", brain, "-o", out/"brain"],check=True)
