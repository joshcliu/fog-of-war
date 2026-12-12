"""Keep both locked controls and add one separate research command."""
from pathlib import Path
import shutil
import tempfile

from benchmarks.v8_wide_deep_forks import build as parent

HERE = Path(__file__).resolve().parent


def build(plan, out):
    with tempfile.TemporaryDirectory(dir=out) as work:
        src = Path(work) / "src"
        parent.generate(plan, src)
        shutil.copyfile(parent.HERE / "probe.hpp", src / "probe.hpp")
        shutil.copyfile(HERE / "alternating.hpp", src / "alternating.hpp")
        brain = src / "brain.cpp"
        code = parent.replace(brain.read_text(), "using namespace obscuro;",
                              '#include "probe.hpp"\n#include "alternating.hpp"\nusing namespace obscuro;')
        start = "        while(std::getline(std::cin,line)){"
        code = parent.replace(code, start, start + """
            if (line.rfind("LABWIDTHDEPTH ", 0) == 0) {
                std::istringstream request(line.substr(14));
                std::string mode, native;
                uint64_t seed;
                if (!(request >> mode >> native >> seed) || !bot || empty)
                    throw std::runtime_error("invalid fork request");
                if (mode == "alternating")
                    std::cout << alternating_opening::probe(*bot, native, seed).json() << std::endl;
                else if (mode == "wide" || mode == "deep")
                    std::cout << wide_deep::probe(*bot, mode == "deep", native, seed).json() << std::endl;
                else throw std::runtime_error("unknown schedule");
                continue;
            }""")
        brain.write_text(code)
        parent.forkable(src, out)
