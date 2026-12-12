"""Port root-value reuse onto a private copy of the verified RC13 package."""
import hashlib
from pathlib import Path
import shutil

PARENT_SEARCH = '95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87'
PARENT_BRAIN = '64aa4c11cf61dd5ec6493253a0e3d034fa9f4732f86c94daa604b404978d7eb8'


def replace(path, sha, edits):
    if path.is_symlink() or path.stat().st_nlink != 1 or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(f'Unexpected source {path}')
    src = path.read_text()
    for a, b in edits:
        if src.count(a) != 1: raise ValueError(a)
        src = src.replace(a, b)
    path.write_text(src)


def install(native):
    old = '''        Vec enters;
        for(auto& g:groups){
            double entered=0.;for(size_t i=0;i<g.roots.size();i++)entered+=g.chance[i]*value(g.roots[i].node,hard_deadline);
            enters.push_back(entered);
        }
        cfr_pass(weighted_roots(false),!me,me,true,hard_deadline);'''
    new = '''        Vec enters;
        if(fused_root_values){
            // Each return is computed before the opponent's regret updates are applied.
            Vec returns;
            cfr_pass(weighted_roots(false),!me,me,true,hard_deadline,&returns);
            size_t at=0;
            for(const auto& group:groups){
                double entered=0.;
                for(double probability:group.chance)entered+=probability*returns[at++];
                enters.push_back(entered);
            }
        }else{
''' + '\n'.join('    '+line for line in old.splitlines()[1:]) + '''
        }'''
    replace(native/'search.hpp',PARENT_SEARCH,[
        ('bool update=true,double deadline=infinity) {','bool update=true,double deadline=infinity,Vec* returns=nullptr) {'),
        ('    for(auto& [node,reach]:roots)if(reach>0)descend(node,reach);',
         '''    if(returns)returns->reserve(roots.size());
    for(auto& [node,reach]:roots){
        double v=reach>0.?descend(node,reach):0.;
        if(returns)returns->push_back(v);
    }'''),
        ('int final_rule=0;', 'bool fused_root_values=false;\n    int final_rule=0;'),
        ('budget_from_start=o.budget_from_start;', 'fused_root_values=o.fused_root_values;budget_from_start=o.budget_from_start;'),
        (old,new)])
    replace(native/'brain.cpp',PARENT_BRAIN,[
        ('using namespace obscuro;', '''using namespace obscuro;
#ifdef FOW_SOLVER_LAB
#include "solver_lab.hpp"
#endif'''),
        ('const double leaf_silent=setting(', 'const bool fused_root_values=setting("FOW_FUSED_ROOT_VALUES",0.)!=0.;\n        const double leaf_silent=setting('),
        ('bot->search->leaf_silent=leaf_silent;', 'bot->search->fused_root_values=fused_root_values;bot->search->leaf_silent=leaf_silent;'),
        ('            size_t seq,count;', '''#ifdef FOW_SOLVER_LAB
            if(line=="LABPASS ABBA" || line=="LABPASS BAAB"){
                if(!bot || empty || !bot->search->actual)throw std::runtime_error("No live tree");
                measure_passes(*bot->search,line.substr(8));continue;
            }
#endif
            size_t seq,count;''')])
    shutil.copy2(Path(__file__).with_name('solver_lab.hpp'),native/'solver_lab.hpp')
