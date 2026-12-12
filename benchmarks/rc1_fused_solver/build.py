"""Reuse root values which the opponent's simultaneous regret update already computes."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.paper_clock.study import sha,save


def adapt(src):
    path=src/'search.hpp'
    base=path.read_text()
    end=base.index('inline Vec purified(')
    companion=(Path(__file__).with_name('joint_pass.inc')).read_text()
    code=base[:end]+companion+'\n'+base[end:]
    code=replace(code,'    bool king_sampling=false;', '    bool fused_solver=false;\n    bool king_sampling=false;')
    old='''        for(auto& g:groups){
            double entered=0.;for(size_t i=0;i<g.roots.size();i++)entered+=g.chance[i]*value(g.roots[i].node,hard_deadline);
            enters.push_back(entered);
        }
        cfr_pass(weighted_roots(false),!me,me,true,hard_deadline);'''
    code=replace(code,old,'''        if(fused_solver) {
            Vec root_values;
            joint_cfr_values(weighted_roots(false),!me,me,hard_deadline,root_values);
            size_t offset=0;
            for(auto& group:groups) {
                check_time(hard_deadline);
                double entered=0.;
                for(double chance : group.chance) entered+=chance*root_values[offset++];
                enters.push_back(entered);
            }
        } else {
'''+ '\n'.join('    '+line for line in old.splitlines())+'\n        }')
    anchor='        if(king_sampling)m.text("rootSampling","king");'
    path.write_text(replace(code,anchor,'        if(fused_solver)m.flag("fusedSolver",true);\n'+anchor))
    path=src/'brain.cpp'
    code=replace(path.read_text(),'        bool empty=false;',
        '        const char* flag=std::getenv("FOGITOS_FUSED_SOLVER");\n        const bool fused=flag && std::string(flag)=="1";\n        bool empty=false;')
    anchor='                        int rounds=prefix?4:opt.rounds;'
    path.write_text(replace(code,anchor,'                        bot->search->fused_solver=fused;\n'+anchor))


def build(parent,out):
    src=out/'sources';src.mkdir()
    for name,digest in read(parent/'build.json')['sources'].items():
        assert sha(parent/'sources'/name)==digest
        shutil.copyfile(parent/'sources'/name,src/name)
    adapt(src)
    subprocess.run(['c++','-O3','-std=c++17','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)
    save(out/'build.json',dict(binary=sha(out/'brain'),sources={f.name:sha(f) for f in src.iterdir()}))
