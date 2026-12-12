"""Add a postdecision measurement command to a copy of the frozen v7 worker."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def build(plan, out):
    src=out/'sources'
    shutil.copytree(ROOT/plan['frozenExperiment']/'sources',src)
    shutil.copyfile(HERE.parent/'v8_archived_reply_forks/probe.hpp',src/'archived_reply.hpp')
    shutil.copyfile(HERE/'forecast.hpp',src/'forecast.hpp')
    brain=src/'brain.cpp'
    body=replace(brain.read_text(),'using namespace obscuro;',
                 '#include "archived_reply.hpp"\n#include "forecast.hpp"\nusing namespace obscuro;')
    loop='        while(std::getline(std::cin,line)){'
    brain.write_text(replace(body,loop,loop+'''
            if(line.rfind("LABFORECAST ",0)==0){
                std::istringstream in(line.substr(12));
                std::string move; uint64_t seed;
                if(!(in>>move>>seed) || !bot || empty)throw std::runtime_error("invalid live forecast");
                std::cout<<live_forecast::run(*bot,move,seed).json()<<std::endl;
                continue;
            }'''))
    subprocess.run(['c++','-O3','-std=c++17','-pthread',str(brain),'-o',str(out/'brain')],check=True)
    paths=[out/'brain',*sorted(f for f in src.iterdir() if f.is_file())]
    hashes={str(f.relative_to(out)):hashlib.sha256(f.read_bytes()).hexdigest() for f in paths}
    (out/'build.json').write_text(json.dumps(hashes,indent=2)+'\n')
