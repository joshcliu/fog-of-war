"""Add one research-only command to the pinned, traversal-instrumented actor."""
from pathlib import Path
import shutil
from unittest.mock import patch

from benchmarks.v8_matched_solver_order import build as instrumented

HERE = Path(__file__).resolve().parent


def build(plan, out):
    compile_forks = instrumented.parent.forkable

    def add_probe(src, dest):
        shutil.copyfile(HERE / "reveal.hpp", src / "reveal.hpp")
        brain = src / "brain.cpp"
        replace = instrumented.parent.replace
        code = replace(brain.read_text(), '#include "order.hpp"', '#include "order.hpp"\n#include "reveal.hpp"')
        loop = "        while(std::getline(std::cin,line)){"
        code = replace(code, loop, loop + """
            if (line.rfind("LABREVEAL ",0)==0) {
                uint64_t seed;
                std::string move, first, second, extra;
                std::istringstream input(line.substr(10));
                if (!(input>>seed>>move>>first>>second) || input>>extra || !bot || empty)
                    throw std::runtime_error("invalid private-view probe");
                std::cout<<reveal_timing::probe(*bot,seed,move,first,second).json()<<std::endl;
                continue;
            }""")
        brain.write_text(code)
        compile_forks(src, dest)

    with patch.object(instrumented.parent, "forkable", add_probe):
        instrumented.build(plan, out)

