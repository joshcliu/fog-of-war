"""Add private move features when supported, leaving the chosen native move intact."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_alias_attack.build import BASE, ROOT


def build(out):
    out.mkdir(parents=True,exist_ok=False)
    src=out/'sources'
    shutil.copytree(BASE,src)
    shutil.copyfile(ROOT/'benchmarks/v7_target_response/menu.hpp',src/'target_menu.hpp')
    shutil.copyfile(Path(__file__).with_name('menu_support.hpp'),src/'menu_support.hpp')
    p=src/'brain.cpp'
    s=replace(p.read_text(),'using namespace obscuro;',
              '#include "target_menu.hpp"\n#include "menu_support.hpp"\nusing namespace obscuro;')
    marker='choice=uci(result.first);m=std::move(result.second);'
    p.write_text(replace(s,marker,marker+"""
                        if (!prefix && std::getenv("FOGITOS_TARGET_ACTOR") && now()+.025<deadline) {
                            const auto& search=*bot->search;
                            if (!search.actual || search.actual->identity != Identity{search.me,bot->history})
                                throw std::runtime_error("shadow reply: stale search history");
                            const auto support=shadow_reply::menu_support(search);
                            m.set("menuHistoryRoots",support.histories);
                            m.set("menuLinkedRoots",support.linked);
                            m.set("menuLinkedMass",support.mass);
                            if (support.mass>0.)
                                m.fields["targetMenu"]=target_response::menu(*bot).fields.at("menu");
                            else m.flag("menuUnsupported",true);
                        }"""))
    subprocess.run(['c++','-std=c++17','-O3','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)
