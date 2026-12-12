"""Build the experimental fork commands on the uncapped opening-census actor."""
from pathlib import Path
import shutil
import tempfile

from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v8_opening_census.build import generate

HERE = Path(__file__).resolve().parent


def build(plan, out):
    with tempfile.TemporaryDirectory(dir=out) as work:
        src = Path(work)/"src"
        generate(plan, src)
        shutil.copyfile(HERE/"probe.hpp", src/"probe.hpp")
        brain = src/"brain.cpp"
        code = replace(brain.read_text(), "using namespace obscuro;", '#include "probe.hpp"\nusing namespace obscuro;')
        loop = "        while(std::getline(std::cin,line)){"
        code = replace(code, loop, loop + '''
            if(line.rfind("LABWIDTHDEPTH ",0)==0){
                std::istringstream request(line.substr(14));
                std::string mode,native;uint64_t seed;
                if(!(request>>mode>>native>>seed) || (mode!="wide" && mode!="deep") || !bot || empty)
                    throw std::runtime_error("invalid fork request");
                std::cout<<wide_deep::probe(*bot,mode=="deep",native,seed).json()<<std::endl;
                continue;
            }''')
        brain.write_text(code)
        forkable(src,out)
