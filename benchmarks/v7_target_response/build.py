"""Build a forkable copy of v7 with a read-only per-move training readout."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v8_exchange_plan.study import shared

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def build(plan, out):
    with TemporaryDirectory(dir=out) as temp:
        source = Path(temp) / 'src'
        shutil.copytree(ROOT / plan['frozenExperiment'] / 'sources', source)
        shutil.copyfile(HERE / 'menu.hpp', source / 'target_menu.hpp')
        brain = source / 'brain.cpp'
        code = replace(brain.read_text(), 'using namespace obscuro;',
                       '#include "target_menu.hpp"\nusing namespace obscuro;')
        loop = '        while(std::getline(std::cin,line)){'
        brain.write_text(replace(code, loop, loop + '''
            if(line=="LABTARGETMENU"){
                if(!bot || empty)throw std::runtime_error("missing target search");
                std::cout<<target_response::menu(*bot).json()<<std::endl;
                continue;
            }'''))
        forkable(source, out)
    paths = [out/'brain', *(p for p in (out/'sources').iterdir() if p.is_file())]
    shared.save(out/'build.json', {str(p.relative_to(out)): shared.sha(p) for p in sorted(paths)})
