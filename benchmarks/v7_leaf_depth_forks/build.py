"""Compare evaluator depth on a snapshot; keep the ordinary matcher at depth one."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def generate(plan,src):
    shutil.copytree(ROOT/plan['frozenExperiment']/'sources',src)
    shutil.copyfile(HERE/'probe.hpp',src/'probe.hpp')
    runtime=src/'runtime.hpp'
    s=replace(runtime.read_text(),'double timeout=10.;','double timeout=10.; int lab_depth=1; bool lab_strict=false;')
    s=replace(s,'send("go depth 1");','send(lab_strict ? "go depth "+std::to_string(lab_depth) : "go depth 1");')
    s=replace(s,'std::string token,move;std::optional<double> score;', 'std::string token,move; int depth=0; std::optional<double> score;')
    s=replace(s,'if(token=="score"){','if(lab_strict && token=="depth"){in>>depth;}else if(token=="score"){')
    s=replace(s,'if(score&&!move.empty())','if(score&&!move.empty()&&(!lab_strict || depth==lab_depth))')
    runtime.write_text(s)
    brain=src/'brain.cpp'
    s=replace(brain.read_text(),'using namespace obscuro;','#include <cstring>\n#include "probe.hpp"\nusing namespace obscuro;')
    loop='        while(std::getline(std::cin,line)){'
    brain.write_text(replace(s,loop,loop+'''
            if(line.rfind("LABLEAF ",0)==0){
                std::istringstream in(line.substr(8));std::string mode;uint64_t seed;
                if(!(in>>mode>>seed)||!bot||empty)throw std::runtime_error("invalid leaf probe");
                std::cout<<leaf_depth::run(*bot,mode,seed).json()<<std::endl;
                continue;
            }'''))


def build(plan,out):
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        src=Path(tmp)/'src'
        generate(plan,src);forkable(src,out)
    files=[out/'brain',*sorted(p for p in (out/'sources').iterdir() if p.is_file())]
    with (out/'build.json').open('x') as f:
        json.dump({str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},f,indent=2)
        f.write('\n')
