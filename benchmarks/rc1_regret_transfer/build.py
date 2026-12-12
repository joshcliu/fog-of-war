"""Build the regret-transfer ablation from the frozen RC1 source manifest."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock.study import save, sha
from benchmarks.rc1_reply_posterior.integration import replace


def build(parent, out):
    src = out / 'sources'
    src.mkdir()
    for name, digest in json.loads((parent / 'build.json').read_text())['sources'].items():
        assert sha(parent / 'sources' / name) == digest
        shutil.copyfile(parent / 'sources' / name, src / name)
    header = src / 'search.hpp'
    code = replace(header.read_text(), '    bool king_sampling=false;', '''
    bool rebase_regrets = false;
    size_t rebased_infos = 0;
    double rebased_mass = 0.;
    bool king_sampling=false;''')
    anchor = '        for(auto& r:roots)reg(r.node);'
    code = replace(code, anchor, anchor+'''
        rebased_infos = 0;
        rebased_mass = 0.;
        if(rebase_regrets) {
            // Harvest and price the old blueprint before conditioning on this turn.
            // Reuse sampled continuations, cached values and the old policy for
            // the first traversal. Only the subsequent regret updates are new.
            size_t inspected = 0;
            for(auto& entry : infos) {
                if((++inspected & 255) == 0) check_time(hard_deadline);
                auto& rm = entry.second->rm;
                double mass = std::accumulate(rm.q.begin(), rm.q.end(), 0.);
                if(mass > 0.) {
                    ++rebased_infos;
                    rebased_mass += mass;
                }
                std::fill(rm.q.begin(), rm.q.end(), 0.);
                std::fill(rm.pred.begin(), rm.pred.end(), 0.);
            }
        }''')
    anchor='        if(king_sampling)m.text("rootSampling","king");'
    header.write_text(replace(code, anchor, '''        if(rebase_regrets) {
            m.set("rebasedInfos",rebased_infos);
            m.set("rebasedRegretMass",rebased_mass);
        }
'''+anchor))
    brain = src / 'brain.cpp'
    code = replace(brain.read_text(), '        bool empty=false;', '''
        const char* rebase_flag = std::getenv("FOGITOS_REBASE_FROM_TURN");
        const size_t first_rebase = rebase_flag ? std::stoul(rebase_flag) : 0;
        bool empty=false;''')
    anchor = '                        int rounds=prefix?4:opt.rounds;'
    brain.write_text(replace(code, anchor, '                        bot->search->rebase_regrets = first_rebase && seq >= first_rebase;\n'+anchor))
    subprocess.run(['c++','-O3','-std=c++17','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)
    save(out/'build.json',dict(binary=sha(out/'brain'), sources={f.name:sha(f) for f in src.iterdir()}))
