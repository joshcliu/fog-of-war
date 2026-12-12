"""Expose the solver's existing reply forecast for each candidate action."""
from pathlib import Path
from zipfile import ZipFile
import subprocess

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_alias_attack.local_check import ROOT


def build(directory):
    sources = directory / 'sources'
    sources.mkdir()
    with ZipFile(ROOT / 'dist/fogitos-v7-tactical32.zip') as archive:
        for name in archive.namelist():
            if name.startswith('native/') and not name.endswith('/'):
                (sources / Path(name).name).write_bytes(archive.read(name))
    previous = ROOT / 'benchmarks/v8_live_reply_forecasts/forecast.hpp'
    code = previous.read_text().split('inline Metrics run(')[0]
    (sources / 'published.hpp').write_text(code + '''
inline Metrics action_forecasts(Search& search) {
    WeightedRoots roots;
    double mass=0.;
    for (const auto& entry : search.weighted_roots(true)) {
        if (entry.first->info==search.actual && entry.second>0.) {
            roots.push_back(entry);
            mass+=entry.second;
        }
    }
    Metrics out;
    if (mass==0.) return out;
    for (auto& entry : roots) entry.second/=mass;
    for (size_t i=0;i<search.actual->actions.size();++i)
        out.fields[uci(search.actual->actions[i])]=json(read(search,roots,i).policy);
    return out;
}
}
''')
    for name, source in [('target_menu.hpp', 'v7_target_response/menu.hpp'),
                         ('menu_support.hpp', 'v7_shadow_reply/menu_support.hpp')]:
        (sources / name).write_bytes((ROOT / 'benchmarks' / source).read_bytes())
    brain = sources / 'brain.cpp'
    code = replace(brain.read_text(), 'using namespace obscuro;',
                   '#include "published.hpp"\n#include "target_menu.hpp"\n#include "menu_support.hpp"\nusing namespace obscuro;')
    marker = 'choice=uci(result.first);m=std::move(result.second);'
    brain.write_text(replace(code, marker, marker + '''
                        const char* requested=std::getenv("FOGITOS_PLAN_READ_TURN");
                        if (!prefix && requested && seq==std::stoul(requested)) {
                            auto& search=*bot->search;
                            if (!search.actual || search.actual->identity!=Identity{search.me,bot->history})
                                throw std::runtime_error("plan readout on stale information");
                            if (shadow_reply::menu_support(search).mass>0.) {
                                m.fields["targetMenu"]=target_response::menu(*bot).fields.at("menu");
                                m.fields["planReplies"]=live_forecast::action_forecasts(search).json();
                            }
                        }'''))
    subprocess.run(['c++', '-std=c++17', '-O3', '-pthread', sources / 'brain.cpp',
                    '-o', directory / 'brain'], check=True)
