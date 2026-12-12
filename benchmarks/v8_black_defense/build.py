from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(parent, out):
    src = out / 'sources'
    shutil.copytree(parent / 'sources', src)
    shutil.copyfile(HERE / 'probe.hpp', src / 'black_defense.hpp')
    brain = src / 'brain.cpp'
    code = replace(brain.read_text(), '#include "pair.hpp"', '#include "pair.hpp"\n#include "black_defense.hpp"')
    brain.write_text(replace(code, '            if(line=="LABACTUAL"){', '''
            if(line.rfind("LABBLACK ",0)==0 && bot && !side && !empty){
                std::istringstream request(line.substr(9));
                std::string move;uint64_t seed;double seconds;
                if(!(request>>move>>seed>>seconds) || seconds<=0 || seconds>5)
                    throw std::runtime_error("bad defense probe");
                auto report=black_defense::probe(bot->belief.states,move,seed,opt.engine,seconds);
                std::cout<<report.json()<<std::endl;
                continue;
            }
            if(line=="LABACTUAL"){'''))
    subprocess.run(['c++','-std=c++17','-O3','-pthread',str(brain),'-o',str(out/'brain')],check=True)
