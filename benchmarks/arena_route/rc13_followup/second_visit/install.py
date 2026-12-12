"""Apply the measured second-visit price to both RC13 leaf evaluation paths."""
from pathlib import Path
import shutil


def change(path, edits):
    if path.is_symlink() or path.stat().st_nlink != 1:
        raise ValueError('expected private source copy')
    text=path.read_text()
    for old,new in edits:
        if text.count(old)!=1:raise ValueError(('different source',path,old))
        text=text.replace(old,new)
    path.write_text(text)


def install(pkg):
    native=pkg/'native'
    shutil.copy2(Path(__file__).with_name('second_visit.hpp'), native/'second_visit.hpp')
    change(native/'search.hpp', [
        ('struct Node;', '#include "second_visit.hpp"\nstruct Node;'),
        ('double leaf_silent=0.;','double leaf_silent=0., second_visit_price=0.;'),
        ('leaf_silent=o.leaf_silent;', 'leaf_silent=o.leaf_silent;second_visit_price=o.second_visit_price;'),
        ('children[i]->value=leaf;', 'children[i]->value=second_visit_value(children[i]->trail,leaf,second_visit_price);'),
        ('children[i]->value=worth;', 'children[i]->value=second_visit_value(children[i]->trail,worth,second_visit_price);'),
        ('m.set("rootWorlds",actual_count);','m.set("rootWorlds",actual_count);\n        if(second_visit_price>0.)m.set("secondVisitLeavesTotal",priced_second_visits.load());')])
    change(native/'brain.cpp', [
        ('const double leaf_silent=setting("FOW_LEAF_SILENT",0.);',
         'const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n        const double second_visit_price=setting("FOW_SECOND_VISIT_DRAW",0.);\n        if(!(second_visit_price>=0. && second_visit_price<=1.))throw std::runtime_error("Invalid second visit price");'),
        ('bot->search->leaf_silent=leaf_silent;','bot->search->leaf_silent=leaf_silent;bot->search->second_visit_price=second_visit_price;')])
