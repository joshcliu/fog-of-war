"""Add an optional CPU neural scorer to the qualified playing adapter."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation import build_playing


def build(base, out):
    build_playing.build(base, out)
    src = out / "sources"
    shutil.copyfile(Path(__file__).with_name("dense.hpp"), src / "dense.hpp")
    path = src / "playing_scorer.hpp"
    code = replace(path.read_text(), "#include <fstream>", '#include <fstream>\n#include "dense.hpp"')
    code = replace(code, "struct Scorer {", "struct Scorer {\n    DenseScorer dense;\n    bool nonlinear = false;")
    code = replace(code, 'if (!(in >> version >> margin >> intercept) || version != "fogitos-allocation-ridge-v1"',
                   '''if (!(in >> version >> margin) || !std::isfinite(margin) || margin < 0.)
            throw std::runtime_error("Invalid allocation model header");
        if (version == "fogitos-allocation-mlp-v1") {
            dense.read(in);
            if (in >> extra) throw std::runtime_error("Trailing allocation MLP data");
            nonlinear = loaded = true;
            return;
        }
        if (!(in >> intercept) || version != "fogitos-allocation-ridge-v1"''')
    code = replace(code, "double value = std::inner_product", "double value = nonlinear ? dense.score(x) : std::inner_product")
    path.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", src/"brain.cpp", "-o", out/"brain"], check=True)
