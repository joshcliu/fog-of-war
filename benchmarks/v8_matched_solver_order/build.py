"""Instrument native traversal counts and expose the fixed-work lab commands."""
from pathlib import Path
import shutil
import tempfile
from benchmarks.v8_wide_deep_forks import build as parent

HERE = Path(__file__).resolve().parent


def build(plan, out):
    with tempfile.TemporaryDirectory(dir=out) as work:
        src = Path(work)/"src"
        parent.generate(plan, src)
        shutil.copyfile(HERE/"order.hpp",src/"order.hpp")
        search = src/"search.hpp"
        code = parent.replace(search.read_text(), "inline double value_visit(", """
namespace solver_work {
    inline thread_local bool enabled=false;
    inline thread_local uint64_t cfr=0, values=0;
}
inline double value_visit(""")
        code = parent.replace(code, "return value_visit(node,deadline,visited);",
                              "auto v=value_visit(node,deadline,visited); if(solver_work::enabled) solver_work::values+=visited; return v;")
        code = parent.replace(code, "for(auto& entry:accum){",
                              "if(solver_work::enabled) solver_work::cfr+=visited;\n    for(auto& entry:accum){")
        search.write_text(code)
        brain=src/"brain.cpp"
        code=parent.replace(brain.read_text(),"using namespace obscuro;",'#include <cstring>\n#include "order.hpp"\nusing namespace obscuro;')
        loop="        while(std::getline(std::cin,line)){"
        code=parent.replace(code,loop,loop+"""
            if (line.rfind("LABORDERPLAN ",0)==0) {
                if (!bot || empty) throw std::runtime_error("no private search");
                std::cout<<solver_order::prepare(*bot,std::stoull(line.substr(13))).json()<<std::endl;
                continue;
            }
            if (line.rfind("LABWIDTHDEPTH ",0)==0) {
                std::string mode,native; uint64_t seed;
                std::istringstream request(line.substr(14));
                if (!(request>>mode>>native>>seed) || !bot || empty) throw std::runtime_error("invalid work request");
                std::cout<<solver_order::solve(*bot,mode,native,seed).json()<<std::endl;
                continue;
            }""")
        brain.write_text(code)
        parent.forkable(src,out)
