"""Build a default-off playable challenger and a read-only diagnostic entry point."""
import argparse
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT/'results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources'


def build(base, out):
    sources = out/'sources'
    shutil.copytree(base, sources)
    shutil.copyfile(HERE/'attack.hpp', sources/'alias_attack.hpp')
    brain = sources/'brain.cpp'
    code = replace(brain.read_text(), 'using namespace obscuro;',
                   '#include "alias_attack.hpp"\nusing namespace obscuro;')
    marker = 'choice=uci(result.first);m=std::move(result.second);'
    code = replace(code, marker, marker + '''
                        const char* aliasMode=std::getenv("FOGITOS_ALIAS_ATTACK");
                        if (!prefix && aliasMode && std::string(aliasMode)=="1") {
                            const double began=now();
                            const double limit=std::min(deadline-.010, began+.060);
                            if (began<limit) choice=uci(alias_attack::select(*bot,result.first,
                                                    opt.seed+uint64_t(seq)*65537,limit,m));
                            m.set("aliasSeconds",now()-began);
                        }''')
    brain.write_text(code)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',brain,'-o',out/'brain'],check=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    out=p.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    build(BASE,out)
