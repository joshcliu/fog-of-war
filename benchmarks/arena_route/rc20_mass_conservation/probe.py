"""Install only the instrumented held-out fork into a separate diagnostic copy."""
from pathlib import Path
import shutil
from install import change
HERE=Path(__file__).resolve().parent
def probe(pkg):
    native=pkg/'native'
    shutil.copy2(HERE/'shadow.inc',native/'shadow.inc')
    p=native/'search.hpp';s=p.read_text()
    s=change(s,'    bool conserve_survivor_mass=', '#include "shadow.inc"\n    bool conserve_survivor_mass=')
    s=change(s,'        if(conserve_survivor_mass && weighted_now', '        shadow_start(history);\n        if(conserve_survivor_mass && weighted_now')
    s=change(s,'        silent_roots=0;silent_prior=0.;','        shadow_verify(history,y,likes,coverage);\n        silent_roots=0;silent_prior=0.;')
    s=change(s,'        hard_deadline=deadline;double start=', '''        const char* tag=std::getenv("FOW_MASS_SHADOW_TURN");
        const bool prep=tag && 2+ply(belief.states[0])/2==std::stoi(tag);
        if(prep)rounds=128;
        hard_deadline=deadline;double start=''')
    s=change(s,'                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);',
        '                    for(int repeat=0;repeat<(prep?16:1);++repeat){expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);}')
    s=change(s,'m.fields["strategy"]=strategy.json();return', 'shadow_note(m);m.fields["strategy"]=strategy.json();return')
    p.write_text(s)
    p=native/'runtime.hpp';s=p.read_text()
    s=change(s,'    ~Evaluator(){shutdown();}', '''    void mass_probe_detach(){
        if(input>=0)close(input);
        if(output>=0)close(output);
        input=output=-1;pid=-1;buffer.clear();
    }
    ~Evaluator(){shutdown();}''');p.write_text(s)
    p=native/'brain.cpp';s=p.read_text()
    s=change(s,'m.text("choice",choice);std::cout<<m.json()', '''m.text("choice",choice);
            if(bot&&bot->search&&bot->search->mass_child){
                std::ofstream out(std::getenv("FOW_MASS_SHADOW_FILE"));out<<m.json();out.close();
                if(!out)::_exit(3);
                for(auto& e:bot->evaluators)e->shutdown();
                ::_exit(0);
            }
            std::cout<<m.json()''');p.write_text(s)
