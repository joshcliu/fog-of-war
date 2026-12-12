"""Attach a read-only, postdecision counterfactual probe to each archived engine."""
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def generate(source, dst):
    shutil.copytree(source, dst)
    shutil.copyfile(HERE/'probe.hpp', dst/'archived_reply.hpp')
    path = dst/'brain.cpp'
    code = replace(path.read_text(), 'using namespace obscuro;', '#include "archived_reply.hpp"\nusing namespace obscuro;')
    anchor = '        while(std::getline(std::cin,line)){'
    path.write_text(replace(code, anchor, anchor + '''
            if(line.rfind("LABARCHIVE ",0)==0){
                std::istringstream input(line.substr(11));
                std::string move; uint64_t seed;
                if(!(input>>move>>seed) || !bot || empty)throw std::runtime_error("invalid archive probe");
                std::cout<<archived_reply::run(*bot,move,seed).json()<<std::endl;
                continue;
            }'''))


def build(plan, out):
    for seat, source in [('rc2', plan['rc2']), ('v7', plan['frozenExperiment'])]:
        dest=out/seat
        dest.mkdir()
        with TemporaryDirectory(dir=dest) as tmp:
            src=Path(tmp)/'src'
            generate(ROOT/source/'sources', src)
            forkable(src, dest)
    files={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest()
           for seat in ('rc2','v7') for p in sorted((out/seat).rglob('*')) if p.is_file()}
    (out/'build.json').write_text(json.dumps(files,indent=2)+'\n')
