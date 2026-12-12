"""Install only the default-off production fix into an isolated stock RC12c copy."""
from pathlib import Path
import hashlib
import shutil

HERE=Path(__file__).resolve().parent

def change(source,before,after):
    if source.count(before)!=1:raise ValueError(('unrecognized source',before))
    return source.replace(before,after)

def install(pkg):
    p=pkg/'native/search.hpp'
    if hashlib.sha256(p.read_bytes()).hexdigest()!='95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87':
        raise ValueError('stock source provenance')
    s=change(p.read_text(),'namespace obscuro {','#include "conserve.hpp"\nnamespace obscuro {')
    s=change(s,'    WeightedRoots weighted_roots(bool gadget) const {','''    bool conserve_survivor_mass=[](){
        const char* flag=std::getenv("FOW_CONSERVE_SURVIVOR_MASS");
        return flag && std::string(flag)=="1";
    }();
    WeightedRoots weighted_roots(bool gadget) const {''')
    s=change(s,'        Vec masses(groups.size(),0.);','''        if(conserve_survivor_mass && weighted_now && weight_hybrid && dropped_on)
            conserve_weighted_histories(groups,weight_selected,history,me);
        Vec masses(groups.size(),0.);''')
    p.write_text(s)
    shutil.copy2(HERE/'conserve.hpp',p.with_name('conserve.hpp'))
