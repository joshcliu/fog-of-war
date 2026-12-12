from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(parent, out):
    src = out / "sources"
    shutil.copytree(parent / "sources", src)
    shutil.copyfile(HERE / "exchange.inc", src / "exchange.inc")
    search = src / "search.hpp"
    code = replace(search.read_text(), '    Search(bool side,', '#include "exchange.inc"\n    Search(bool side,')
    code = replace(code, '        hard_deadline=deadline;double start=now();',
                   '        const bool verify=exchange_armed; exchange_armed=false; ExchangeStats exchange;\n'
                   '        hard_deadline=deadline;double start=now();')
    code = replace(code, 'RNG random(seed);bool exploring=me;', 'RNG random(seed);bool exploring=me; bool checked=false;')
    code = replace(code, '                            if(paper_v2){', '''                            if(verify && worker==0 && !checked && now()>=constructed+.70*seconds){
                                checked=true;
                                verify_exchange(history,*engine,loop_end,exchange);
                                if(now()>=loop_end || stop)break;
                            }
                            if(paper_v2){''')
    code = replace(code, '        m.set("positions",belief.states.size());', '''        if(verify){
            m.flag("exchangeArmed",true);
            m.text("exchangeLead",exchange.lead);m.text("exchangeAlternative",exchange.alternative);
            m.set("exchangeOpportunities",exchange.opportunities);m.set("exchangeCompleted",exchange.completed);
            m.set("exchangeExpansions",exchange.expansions);m.set("exchangeMaxCaptures",exchange.max_captures);
            m.set("exchangeSeconds",exchange.seconds);
        }
        m.set("positions",belief.states.size());''')
    search.write_text(code)
    brain = src / "brain.cpp"
    worker = replace(brain.read_text(), '            if(line=="LABACTUAL"){', '''            if(line=="LABVERIFYEXCHANGE" && bot){
                bot->search->exchange_armed=true;
                std::cout<<"{\\"armed\\":true}"<<std::endl;
                continue;
            }
            if(line=="LABACTUAL"){''')
    worker = replace(worker, '            m.set("seq",seq);', '            if(bot)bot->search->exchange_armed=false;\n            m.set("seq",seq);')
    brain.write_text(worker)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(brain),"-o",str(out/"brain")],check=True)

