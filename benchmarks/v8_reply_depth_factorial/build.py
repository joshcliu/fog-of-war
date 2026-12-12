"""Install an opt-in fork-only probe into a copy of the submitted v7 source."""
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def generate(plan, src):
    shutil.copytree(ROOT/plan['frozenExperiment']/'sources',src)
    shutil.copyfile(HERE/'probe.hpp',src/'probe.hpp')
    header=src/'search.hpp'
    code=replace(header.read_text(),'inline double value_visit(','''namespace lab_work {
    inline thread_local bool active=false;
    inline thread_local int base_ply=0,max_depth=0;
    inline thread_local uint64_t cfr=0,values=0,children=0,reply=0,responses=0,beyond=0;
}
inline double value_visit(''')
    code=replace(code,'return value_visit(node,deadline,visited);','auto value=value_visit(node,deadline,visited); if(lab_work::active)lab_work::values+=visited; return value;')
    code=replace(code,'for(auto& entry:accum){','if(lab_work::active)lab_work::cfr+=visited;\n    for(auto& entry:accum){')
    header.write_text(replace(code,'expansions++;return true;','''expansions++;
            if(lab_work::active){
                int depth=ply(node->board)-lab_work::base_ply;
                lab_work::max_depth=std::max(depth,lab_work::max_depth);
                lab_work::children+=node->children.size();
                lab_work::reply+=depth==1; lab_work::responses+=depth==2; lab_work::beyond+=depth>2;
            }
            return true;'''))
    brain=src/'brain.cpp'
    code=replace(brain.read_text(),'using namespace obscuro;', '#include "probe.hpp"\nusing namespace obscuro;')
    loop='        while(std::getline(std::cin,line)){'
    brain.write_text(replace(code,loop,loop+'''
            if(line.rfind("LABREPLYDEPTH ",0)==0){
                std::istringstream args(line.substr(14));
                std::string mode; uint64_t seed;
                if(!(args>>mode>>seed) || !bot || empty)throw std::runtime_error("bad probe command");
                std::cout<<reply_depth::run(*bot,mode,seed).json()<<std::endl;
                continue;
            }'''))


def build(plan,out):
    with tempfile.TemporaryDirectory(dir=out) as temp:
        src=Path(temp)/'src'
        generate(plan,src)
        forkable(src,out)
    files=[out/'brain',*sorted(p for p in (out/'sources').iterdir() if p.is_file())]
    hashes={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with (out/'build.json').open('x') as f:
        json.dump(hashes,f,indent=2)
        f.write('\n')
