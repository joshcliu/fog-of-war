"""Isolate the serial paired audit to its experimental package only."""
from pathlib import Path
import shutil
from install import install


def instrument(package):
    install(package)
    path=package/"native/search.hpp"
    src=path.read_text()
    def sub(before,after):
        nonlocal src
        if src.count(before)!=1: raise ValueError("Unexpected benchmark anchor "+before)
        src=src.replace(before,after)
    sub("    CarryTransitions transitions;",'    bool carry_bench=false;\n#include "verify.hpp"\n    CarryTransitions transitions;')
    sub("        hard_deadline=deadline;double start=",'''        carry_bench=std::getenv("FOW_CARRY_BENCH")!=nullptr;
        bool bench_prepare=false;
        if(carry_bench){
            const auto turn=std::stoul(std::getenv("FOW_CARRY_BENCH"));
            bench_prepare=rounds>0 && turn==1+ply(belief.states.at(0))/2;
            if(bench_prepare)rounds=128;
        }
        hard_deadline=deadline;double start=''')
    sub("if(evaluators.size()>1&&roots.size()>=64){","if(!carry_bench&&evaluators.size()>1&&roots.size()>=64){")
    sub("                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);",
        """                    for(int j=0;j<(bench_prepare?16:1);++j){
                        expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);
                    }""")
    sub('construct(belief,history);phase="solve";double constructed=now();',
        '''construct(belief,history);phase="solve";double constructed=now();
        std::string witness;
        if(carry_bench && std::getenv("FOW_CARRY_WITNESS"))witness=transition_witness();''')
    sub('Metrics m;m.text("implementation","cpp");','''Metrics m;m.text("implementation","cpp");
        if(carry_bench){m.flag("benchPrepare",bench_prepare);m.text("benchWitness",witness);
            m.text("benchChoice",uci(actual->actions.at(choice)));}''')
    path.write_text(src)
    shutil.copyfile(Path(__file__).with_name("verify.hpp"),path.with_name("verify.hpp"))
    # Two UCI workers can otherwise race to assign belief parents and carry different TT states.
    brain=package/"native/brain.cpp"
    text=brain.read_text()
    old="for(size_t e=0;e<bot->evaluators.size();e++)\n                    bot->belief.engines.push_back"
    if text.count(old)!=1:raise ValueError("Unexpected belief evaluator loop")
    brain.write_text(text.replace(old,'for(size_t e=0;e<(std::getenv("FOW_CARRY_BENCH")?1:bot->evaluators.size());e++)\n                    bot->belief.engines.push_back'))
