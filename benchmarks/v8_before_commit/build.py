"""Expose one opening preparation boundary on a copy of the eight-turn census actor."""
from pathlib import Path
import shutil
import tempfile

from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v8_opening_census.build import generate

HERE = Path(__file__).resolve().parent


def build(plan, out):
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        src = Path(tmp)/"src"
        generate(plan, src)
        shutil.copyfile(HERE/"plans.hpp", src/"plans.hpp")
        header = src/"search.hpp"
        code = header.read_text()
        marker = "if(opening_active && branch_policy && window_end-now()>.025){"
        code = replace(code, marker, '''const bool boundary=opening_active && branch_policy && std::getenv("FOGITOS_PLAN_TURN") &&
                std::to_string(own_turn)==std::getenv("FOGITOS_PLAN_TURN");
            m.flag("planBoundary",boundary);
            if(!boundary && opening_active && branch_policy && window_end-now()>.025){''')
        header.write_text(code)
        brain = src/"brain.cpp"
        code = replace(brain.read_text(), "using namespace obscuro;", '#include "plans.hpp"\nusing namespace obscuro;')
        marker = "        while(std::getline(std::cin,line)){"
        code = replace(code, marker, marker+'''
            if(line.rfind("LABPLAN ",0)==0){
                std::istringstream req(line.substr(8));std::string mode,move;uint64_t seed;double seconds;
                if(!(req>>mode>>move>>seed>>seconds) || (mode!="before" && mode!="after") ||
                    !(seconds>0. && seconds<=.60) || !bot || empty)throw std::runtime_error("invalid plan request");
                std::cout<<opening_plans::run(*bot,mode,move,seed,seconds).json()<<std::endl;continue;
            }''')
        brain.write_text(code)
        forkable(src,out)
