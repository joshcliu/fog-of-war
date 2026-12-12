"""Install the shared fixed-work instrumentation in a clean stock tree or the reuse tree."""
from pathlib import Path
import shutil
from install import install

HERE=Path(__file__).resolve().parent
def patch(path,old,new):
    src=path.read_text()
    if src.count(old)!=1:raise ValueError(('unexpected anchor',str(path),old[:65]))
    path.write_text(src.replace(old,new))

def prepare(pkg,reuse):
    n=pkg/'native'
    if reuse:install(pkg)
    s=n/'search.hpp'
    patch(s,'    WeightedRoots weighted_roots(bool gadget) const {', '''    bool carry_bench=false;
#include "verify.hpp"
    WeightedRoots weighted_roots(bool gadget) const {''')
    patch(s,'        hard_deadline=deadline;double start=', '''        carry_bench=std::getenv("FOW_CARRY_BENCH")!=nullptr;
        bool bench_prepare=false;
        if(carry_bench){
            const auto turn=std::stoul(std::getenv("FOW_CARRY_BENCH"));
            bench_prepare=rounds>0 && turn==1+ply(belief.states.at(0))/2;
            if(bench_prepare)rounds=128;
        }
        hard_deadline=deadline;double start=''')
    patch(s,'if(evaluators.size()>1&&roots.size()>=64){','if(!carry_bench&&evaluators.size()>1&&roots.size()>=64){')
    patch(s,'                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);','''                    for(int j=0;j<(bench_prepare?16:1);++j){
                        expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);
                    }''')
    patch(s,'construct(belief,history);phase="solve";double constructed=now();','''construct(belief,history);phase="solve";double constructed=now();
        std::string witness;
        if(carry_bench && std::getenv("FOW_CARRY_WITNESS"))witness=transition_witness();''')
    patch(s,'Metrics m;m.text("implementation","cpp");','''Metrics m;m.text("implementation","cpp");
        if(carry_bench){m.flag("benchPrepare",bench_prepare);m.text("benchWitness",witness);
            m.text("benchChoice",uci(actual->actions.at(choice)));}''')
    shutil.copyfile(HERE/'verify.hpp',n/'verify.hpp')
    shutil.copyfile(HERE/'cap_session.hpp',n/'cap_session.hpp')
    brain=n/'brain.cpp'
    patch(brain,'int main(', '#include "cap_session.hpp"\nint main(')
    patch(brain,'const double clock_reserve=', 'CapSession cap_session;\n        const double clock_reserve=')
    patch(brain,'for(size_t e=0;e<bot->evaluators.size();e++)\n                    bot->belief.engines.push_back',
          'for(size_t e=0;e<(std::getenv("FOW_CARRY_BENCH")?1:bot->evaluators.size());e++)\n                    bot->belief.engines.push_back')
    patch(brain,'auto started=now();','std::ostringstream observations;size_t view_index=0;auto started=now();')
    patch(brain,'if(fb_observe(&bot->belief,v.c_str(),0.)){','''if(cap_session.active)
                            bot->belief.capacity=cap_session.capacity(seq,view_index,bot->belief.capacity,opt.capacity);
                        if(fb_observe(&bot->belief,v.c_str(),0.)){''')
    patch(brain,'                    bot->history=bot->recall.append(bot->history,"o:"+v);','''                    if(cap_session.active){
                        observations<<view_index<<":"<<bot->belief.capacity<<":"<<cap_session.witness(bot->belief)<<" ";
                        ++view_index;
                    }
                    bot->history=bot->recall.append(bot->history,"o:"+v);''')
    patch(brain,'m.set("beliefSeconds",elapsed);','if(cap_session.active)m.text("capViews",observations.str());\n                m.set("beliefSeconds",elapsed);')
