"""Build opt-in 32-root controls from the submitted worker sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_learned_root_prior.build import HERE as PRIOR
HERE=Path(__file__).resolve().parent


def build(base,out):
    src=out/'sources';shutil.copytree(base,src)
    for name in ('sampler.hpp','live.inc'):shutil.copy(HERE/name,src/name)
    shutil.copy(PRIOR/'client.hpp',src/'client.hpp')
    search=src/'search.hpp'
    s=replace(search.read_text(),'#include "runtime.hpp"','#include "client.hpp"\n#include "sampler.hpp"')
    s=replace(s,'    void construct(const Pool& belief,Hist history) {',
        '#include "live.inc"\n    void construct(const Pool& belief,Hist history) {\n'
        '        sample_seconds=0.;sample_expired=false;sample_candidates=0;sample_swaps=0;')
    s=replace(s,'        if(opponent_weights&&!opponent_weights->empty()&&wanted)',
         '        if(sampler_client && wanted)picked=learned_draw(belief,wanted,accept);\n'
         '        else if(opponent_weights&&!opponent_weights->empty()&&wanted)')
    assert s.count('(king_sampling||opponent_weights)')==2
    s=s.replace('(king_sampling||opponent_weights)','(king_sampling||opponent_weights||sampler_client)')
    s=replace(s,'        double loop_end=std::min(constructed+seconds,deadline)',
       '        if(sampler_client)seconds=std::max(.001,seconds-sample_seconds);\n'
       '        double loop_end=std::min(constructed+seconds,deadline)')
    orig='        m.set("recallEntries",recall.links.size());'
    s=replace(s,orig,orig+'\n        m.set("sampleCandidates",sample_candidates); m.set("tacticalSwaps",sample_swaps);'
           '\n        m.set("samplerSeconds",sample_seconds); m.flag("samplerExpired",sample_expired); m.flag("tacticalEnabled",tactical_enabled);')
    search.write_text(s)
    path=src/'brain.cpp';s=replace(path.read_text(),'        Fallback fallback','''        std::unique_ptr<PlacementClient> model;
        const char* mode=std::getenv("FOW_TACTICAL32");
        bool tactical=mode&&std::string(mode)=="tactical";
        if(role=="candidate" && (tactical || (mode&&std::string(mode)=="current"))){
            opt.worlds=32;model=std::make_unique<PlacementClient>(side);
        }
        Fallback fallback''')
    s=replace(s,'            if(actual!="-"){','            if(actual!="-"){\n                if(model)model->events.push_back(actual);')
    s=replace(s,'                views.push_back(view);','                views.push_back(view);\n                if(model)model->events.push_back(view);')
    s=replace(s,'                        auto result=bot->search->solve(',
        '                        bot->search->sampler_client=model.get();bot->search->tactical_enabled=tactical;\n                        auto result=bot->search->solve(')
    s=replace(s,'                    bot->record_move(parse_move(forced));choice=forced;',
         '                    bot->record_move(parse_move(forced));choice=forced;\n                    if(model)model->events.push_back(forced);')
    path.write_text(s)
    subprocess.run(['c++','-O3','-std=c++17','-pthread',path,'-o',out/'brain'],check=True)
