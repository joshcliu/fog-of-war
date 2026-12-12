"""Build the opt-in clock-charged search allocator from pinned v6 sources."""
import shutil
import subprocess
from pathlib import Path

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation import build_midturn

HERE = Path(__file__).resolve().parent


def build(base, out):
    # Keep the qualified target selection and expansion logic. Strip fork/IPC,
    # UCI restarts and all clock rebasing from the real-time playing path.
    build_midturn.build(base, out)
    src = out/"sources"
    shutil.copyfile(HERE/"playing_scorer.hpp", src/"playing_scorer.hpp")
    path = src/"brain.cpp"
    s = replace(path.read_text(), 'bool side=std::string(argv[2])=="w";',
                'bool side=std::string(argv[2])=="w";\n'
                '        if(role=="candidate") allocation_policy::model.load(std::getenv("FOW_RESEARCH_ALLOCATION_MODEL"));')
    first, end = s.index('            if(line=="LABMID"'), s.index('            size_t seq,count;')
    s = s[:first] + s[end:]
    s = replace(s, "auto result=bot->search->solve", """auto& selector=allocation_policy::model;
                        selector.enabled=selector.loaded && !prefix;
                        selector.own_moves=bot->own_moves;selector.bank=bank;
                        auto result=bot->search->solve""")
    path.write_text(s)
    path = src/"search.hpp"
    s = replace(path.read_text(), '#include "threat_search.hpp"', '#include "threat_search.hpp"\n#include "playing_scorer.hpp"')
    s = replace(s, 'const bool midturn=allocation_lab::armed;', 'const bool midturn=allocation_policy::model.enabled;\n        Vec predictions;Metrics audit_rows;double score_seconds=0.;')
    first = s.index("            for(auto& e:evaluators)e->shutdown();", s.index("prefix_rounds=completed"))
    end = s.index('            if((allocation_mode=="leader"',first)
    s = s[:first] + """            const double resumed=parked_at;
            allocation_mode=allocation_policy::model.choose(*actual,resume_left,predictions);
            score_seconds=now()-parked_at;
            if(std::getenv("FOW_RESEARCH_ALLOCATION_AUDIT")){
                for(size_t i=0;i<actual->actions.size();++i)
                    audit_rows.fields[uci(actual->actions[i])]=array_json({actual->rm.strategy[i],actual->utilities[i],
                        actual->selected[i],actual->m2[i]/actual->count[i]});
            }
""" + s[end:]
    # Stop preparing the target root distribution if the reserved slice is over.
    s = replace(s,"                for(const auto& g:groups)for(size_t i=0;i<g.roots.size();++i){", """                bool expired=false;
                const double until=std::min(loop_end,constructed+seconds*.8);
                for(const auto& g:groups){
                    if(expired)break;
                    for(size_t i=0;i<g.roots.size();++i){
                    if(i%64==0 && now()>=until){expired=true;break;}""")
    s = replace(s,"                target_draw=std::discrete_distribution<size_t>(mass.begin(),mass.end());", """                }
                if(expired){target_roots.clear();target_move.clear();allocation_mode="native";}
                else target_draw=std::discrete_distribution<size_t>(mass.begin(),mass.end());""")
    s = replace(s,'m.text("allocationDigest",lab_tree_digest());',
                'm.fields["predictedPointGains"]=array_json(predictions);m.set("selectorSeconds",score_seconds);if(!audit_rows.fields.empty())m.fields["auditRows"]=audit_rows.json();')
    path.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
