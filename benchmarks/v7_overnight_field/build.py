"""Build optional independent verification and observation-conditioned preparation."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v7_sighting_games.build import digest, once

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

def build(p, out):
    parent = ROOT/p['sourceStudy']
    src = out/'sources'
    shutil.copytree(parent/'sources',src)
    h = src/'search.hpp'
    code = once(h.read_text(), 'double value=0.;\n    bool terminal=', 'double value=0.,initial_value=0.;\n    bool terminal=')
    code = once(code, '            std::lock_guard<std::mutex> guard(mutex);\n            Identity id',
                '            for(auto& child:children)child->initial_value=child->value;\n            std::lock_guard<std::mutex> guard(mutex);\n            Identity id')
    anchor='    std::pair<Move,Metrics> solve('
    code=once(code,anchor,(HERE/'search.inc').read_text()+'\n'+anchor)
    code=once(code,'        double loop_end=', '''        const char* feature=std::getenv("FOGITOS_NIGHT");
        const std::string mode=feature?feature:"";
        const bool eligible=feature && !rounds && spare_bank>=45. && seconds>=.20 && hard_deadline-now()>1.8;
        if(eligible && mode=="ordinary-extra")seconds+=.4/1.1;
        double loop_end=''')
    code=once(code,'        phase="settle";','''        size_t before_settle=0;
        if(eligible && mode=="verify" && seen){
            auto copy=rng;
            auto before=purified(actual->rm.strategy,stable,pmax==0.);
            before_settle=pmax==0.?draw(before,copy):size_t(std::max_element(before.begin(),before.end())-before.begin());
        }
        phase="settle";''')
    anchor='        m.fields["strategy"]=strategy.json();'
    code=once(code,anchor,'''        if(feature){
            m.text("nightMode",mode);m.flag("nightEligible",eligible);
            if(mode=="prepare")measure_reuse(weighted,m);
            const double begin=now(), end=std::min(begin+.4,hard_deadline-.20);
            const auto original=choice;
            if(eligible && end>begin+.035 && actual->actions.size()>1){
                const double original_deadline=hard_deadline;
                hard_deadline=end;
                try {
                    if(mode=="verify"){
                        size_t alt=before_settle;
                        if(alt==choice){
                            alt=choice?0:1;
                            for(size_t i=0;i<actual->actions.size();++i)
                                if(i!=choice && actual->utilities[i]>actual->utilities[alt])alt=i;
                        }
                        m.text("challengedMove",uci(actual->actions[alt]));
                        if(actual->utilities[choice]-actual->utilities[alt]<=.12)
                            choice=verify_final(belief,choice,alt,end,m);
                    }else if(mode=="prepare")prepare_conditionals(weighted,choice,end,m);
                } catch(const Deadline&){choice=original;m.flag("nightInterrupted",true);}
                hard_deadline=original_deadline;
            }
            m.text("nativeMove",uci(actual->actions[original]));m.flag("verificationChanged",choice!=original);
            m.set("afterSearchSeconds",now()-begin);
        }
'''+anchor)
    h.write_text(once(code,'    const StateWeights* opponent_weights=', '    double spare_bank=0.;\n    const StateWeights* opponent_weights='))
    b=src/'brain.cpp'
    b.write_text(once(b.read_text(),'                        auto result=bot->search->solve','                        bot->search->spare_bank=bank-elapsed;\n                        auto result=bot->search->solve'))
    subprocess.run(['c++','-std=c++17','-O3','-pthread',b,'-o',out/'brain'],check=True)
    tests={}
    for name,source in [('reference',HERE.parent/'v7_sighting_games/contract.cpp'),('night',HERE/'contract.cpp')]:
        binary=out/(name+'-contract')
        subprocess.run(['c++','-std=c++17','-O2','-pthread','-I',src,source,'-o',binary],check=True)
        tests[name]=subprocess.check_output([binary],text=True).strip()
    return dict(brain=digest(out/'brain'),contracts=tests,sources={f.name:digest(f) for f in src.iterdir() if f.is_file()})
