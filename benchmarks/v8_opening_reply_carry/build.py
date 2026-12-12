"""Add a private-history carry experiment to a hash-verified copy of the wide engine."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v8_root_width import study as wide

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
replace = wide.grid.engine.replace_once


def generate(plan, dest):
    source = ROOT / plan["wideSources"]
    shutil.copytree(source, dest)
    for f in dest.iterdir():
        if f.is_file():
            assert wide.grid.engine.digest(f) == plan["remoteHashes"][str((source/f.name).relative_to(ROOT))]
    shutil.copy2(HERE/"opening.inc", dest)
    prepare = (ROOT/"benchmarks/v7_opening_clocks/branch_preparation.inc").read_text()
    (dest/"branch_preparation.inc").write_text(prepare)
    header = dest/"search.hpp"
    s = replace(header.read_text(), '#include "live.inc"', '#include "live.inc"\n#include "opening.inc"\n#include "branch_preparation.inc"')
    s = replace(s, 'double p=info.rm.strategy[i];\n                if(info.player==me)walk',
                '''double p=info.rm.strategy[i];
                if(study_clock && own_turn<=11 && info.player!=me)
                    observe_old_edge(node,i,target_ply,actual_history);
                if(info.player==me)walk''')
    s = replace(s, 'auto next=harvest', '''seen_paths=deep_paths=0; seen_replies.clear(); deep_replies.clear();
        auto next=harvest''')
    s = replace(s, '        requested_roots=wanted;', '''        wanted=opening_refill(belief,represented,wanted);
        requested_roots=wanted;''')
    s = replace(s, 'for(auto& r:roots)expand(r.node,*evaluators[0]);', '''double fresh_cost=0.; size_t fresh_n=0;
        for(auto& r:roots){
            if(opening_active && branch_policy && r.fresh){
                double before=now(); expand(r.node,*evaluators[0]);
                fresh_cost+=now()-before; ++fresh_n;
            }else expand(r.node,*evaluators[0]);
        }
        if(fresh_n)fresh_root_seconds=.5*fresh_root_seconds+.5*std::max(.0001,fresh_cost/fresh_n);''')
    s = replace(s, '        construct(belief,history);', '''        window_end=std::min(start+4.,deadline-.25);
        construct(belief,history);''')
    s = replace(s, 'const double loop_end = ordinaryEnd + grant;', '''const double prep_allowance=opening_active && branch_policy ? .60 : 0.;
        const double loop_end = opening_active ? window_end-.10-prep_allowance : ordinaryEnd+grant;''')
    s = replace(s, 'const double half = constructed + seconds / 2;', '''const double half = opening_active ? constructed+std::max(0.,loop_end-constructed)/2 : constructed+seconds/2;''')
    anchor = 'm.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};'
    s = replace(s, anchor, '''m.fields["strategy"]=strategy.json();
        if(study_clock){
            m.flag("openingActive",opening_active);
            m.set("openingAllowance",opening_active ? window_end-start : 0.);
            m.set("priorViewPaths",seen_paths); m.set("priorResponsePaths",deep_paths);
            m.text("priorReplyMoves",reply_list(seen_replies)); m.text("priorDeepReplyMoves",reply_list(deep_replies));
            if(opening_active && branch_policy && window_end-now()>.025){
                // Existing preparation reserves .20s internally. Its final deadline is the common window.
                prepare_branches(history,actual->actions.at(choice),m,window_end+.20);
                prepared_roots.clear(); already_expanded.clear(); prepared_move.clear();
            }
            m.set("openingSearchElapsed",now()-start);
        }
        return {actual->actions.at(choice),m};''')
    header.write_text('#include <set>\n'+s)
    brain = dest/"brain.cpp"
    s = replace(brain.read_text(), '        Fallback fallback', '''        const char* mode_env=std::getenv("FOGITOS_OPENING_CARRY");
        const std::string opening_mode=mode_env?mode_env:"off";
        if(opening_mode!="off" && opening_mode!="ordinary" && opening_mode!="prepared")
            throw std::runtime_error("Unknown opening policy");
        Fallback fallback''')
    s = replace(s, '                        auto result=bot->search->solve', '''                        bot->search->own_turn=seq;
                        bot->search->study_clock=opening_mode!="off";
                        bot->search->branch_policy=opening_mode=="prepared";
                        bot->search->opening_active=opening_mode!="off" && seq<=10 && !rounds && bank>=40.
                            && deadline-now()>=4.25;
                        auto result=bot->search->solve''')
    brain.write_text(s)


def build(plan, out):
    sources = out/"sources"
    generate(plan, sources)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",sources/"brain.cpp","-o",out/"brain"],check=True)
    digest = wide.grid.engine.digest
    return {"brain":digest(out/"brain"),"sources":{f.name:digest(f) for f in sources.iterdir() if f.is_file()}}
