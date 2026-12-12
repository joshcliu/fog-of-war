"""Install the opt-in T2 affordability rule into an independent RC13 source copy."""
import hashlib
from pathlib import Path
import sys


def edit(path, expected, changes):
    if path.is_symlink() or path.stat().st_nlink != 1 or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
        raise ValueError(('Unexpected source',path))
    text=path.read_text()
    for before, after in changes:
        if text.count(before)!=1:
            raise ValueError(('Unexpected insertion point',path,before))
        text=text.replace(before,after)
    path.write_text(text)


def install(native):
    declaration = '    bool stopped_early=false,budget_from_start=false,hold_choice=false;'
    prepare = '        if(sampler_client)seconds=std::max(.001,seconds-sample_seconds);'
    metric = '        m.set("constructionSeconds",constructed-start);'
    edit(native/'search.hpp','95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87',[
        (declaration,declaration+'\n    double affordability_before_setup=infinity;'),
        (prepare,prepare+'''
        const double ordinary_refine=seconds;
        if(!rounds && std::isfinite(affordability_before_setup))
            seconds=std::min(seconds,std::max(.10,affordability_before_setup-(constructed-start)));'''),
        (metric,'''        if(!rounds && std::isfinite(affordability_before_setup)){
            m.set("ordinaryRefinement",ordinary_refine);
            m.set("affordableRefinement",seconds);
        }
'''+metric)])
    history='        std::string line;\n        while(std::getline(std::cin,line)){'
    read='            timespec stamp{};'
    assign='                        const double whole=std::min(guarded('
    done='            m.set("seq",seq);'
    edit(native/'brain.cpp','64aa4c11cf61dd5ec6493253a0e3d034fa9f4732f86c94daa604b404978d7eb8',[
        ('#include "adaptive.hpp"','#include "adaptive.hpp"\n#include <deque>'),
        (history,'''        const bool affordable=setting("FOW_AFFORDABLE_T2",0.)>0.;
        const double clock_increment=setting("FOW_AFFORDABLE_INCREMENT",2.);
        std::deque<double> completed_residuals;
        double previous_bank=0., previous_modelled=0.;
        size_t previous_live=0;
'''+history),
        (read,'''            if(affordable && previous_live && seq==previous_live+1 && forced=="-"){
                double spent=previous_bank+clock_increment-bank;
                completed_residuals.push_back(std::max(0.,spent-previous_modelled));
                if(completed_residuals.size()>5)completed_residuals.pop_front();
            }
            previous_live=0;
            double affordable_tail=0.;
'''+read),
        (assign,'''                        if(affordable && !prefix && !rounds){
                            auto residuals=completed_residuals;
                            std::sort(residuals.begin(),residuals.end());
                            size_t n=residuals.size();
                            double tail=n?(residuals[(n-1)/2]+residuals[n/2])*.5:0.;
                            affordable_tail=tail;
                            bot->search->affordability_before_setup=clock_increment+(bank-12.)/40.-elapsed-tail;
                        }else bot->search->affordability_before_setup=infinity;
'''+assign),
        (done,'''            if(affordable && !prefix && bot && !plain){
                auto timer=[&](const char* key){auto hit=m.fields.find(key);
                    return hit==m.fields.end()?0.:std::stod(hit->second);};
                m.set("affordablePriorResidual",affordable_tail);m.set("affordablePriorCount",completed_residuals.size());
                previous_bank=bank;previous_modelled=timer("beliefSeconds")+timer("searchSeconds");previous_live=seq;
            }
'''+done)])


if __name__=='__main__':
    install(Path(sys.argv[1]))
