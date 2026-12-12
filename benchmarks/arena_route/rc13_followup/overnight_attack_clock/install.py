"""Apply the material-scaled attack credit to an isolated castling-repaired RC13."""
from pathlib import Path
import shutil


def edit(path, replacements):
    if path.is_symlink() or path.stat().st_nlink!=1:
        raise ValueError('Expected a private copy')
    contents=path.read_text()
    for before,after in replacements:
        if contents.count(before)!=1:
            raise ValueError(('Unexpected source',path.name,before))
        contents=contents.replace(before,after)
    path.write_text(contents)


def install(package):
    native=package/'native'
    shutil.copyfile(Path(__file__).with_name('material_attack.hpp'),native/'material_attack.hpp')
    replacements=[
        ('struct Node;', '#include "material_attack.hpp"\nstruct Node;'),
        ('double leaf_silent=0.;','''double leaf_silent=0.;
    bool material_attack=false;
    std::atomic<uint64_t> increased_attack{0}, decreased_attack{0};
    double silent_credit(const State& s) {
        if(!material_attack)return leaf_silent;
        const double credit=material_attack_credit(s,me,leaf_silent);
        if(credit>leaf_silent)increased_attack.fetch_add(1,std::memory_order_relaxed);
        if(credit<leaf_silent)decreased_attack.fetch_add(1,std::memory_order_relaxed);
        return credit;
    }'''),
        ('leaf_silent=o.leaf_silent;', 'leaf_silent=o.leaf_silent;material_attack=o.material_attack;'),
        ('m.set("rootWorlds",actual_count);','''m.set("rootWorlds",actual_count);
        m.set("attackCreditUpTotal",increased_attack.load());
        m.set("attackCreditDownTotal",decreased_attack.load());''')]
    for name,state in [('leaf','boards[i]'),('worth','item.boards[i]')]:
        old=f'{name}+leaf_silent*(1.-{name})'
        replacements.append((old, f'{name}+silent_credit({state})*(1.-{name})'))
    edit(native/'search.hpp',replacements)
    edit(native/'brain.cpp',[('bot->search->leaf_silent=leaf_silent;',
         'bot->search->leaf_silent=leaf_silent;bot->search->material_attack=setting("FOW_MATERIAL_ATTACK",0.)==1.;')])
