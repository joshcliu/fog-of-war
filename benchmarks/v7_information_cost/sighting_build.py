"""Generate an experimental worker from the immutable v7 native sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(source, out):
    src = out / "sources"
    shutil.copytree(source, src)
    for name in ("sighting.hpp", "sighting_search.inc"):
        shutil.copy2(HERE / name, src / name)
    h = src / "search.hpp"
    code = replace(h.read_text(), "struct PRM {", '#include "sighting.hpp"\nstruct PRM {')
    # Use the same residual-policy update as the tested v6 opponent-history model.
    code = replace(code, "    uint64_t visits=0;", """
    struct SightingModel { Vec residual; std::vector<size_t> captures; };
    std::unique_ptr<SightingModel> sighting;
    void mix_sighting() {
        sighting->residual = rm.strategy;
        for (double& p : rm.strategy) p *= .75;
        for (size_t j : sighting->captures) rm.strategy[j] += .25 / sighting->captures.size();
    }
    void learn(const Vec& utility) {
        if (sighting) rm.strategy = sighting->residual;
        rm.observe(utility);
        if (sighting) mix_sighting();
    }
    uint64_t visits=0;""")
    code = replace(code, "if(update)info.rm.observe(entry.utility);", "if(update)info.learn(entry.utility);")
    code = replace(code, "    bool king_sampling=false;", '    bool king_sampling=false;\n#include "sighting_search.inc"')
    marker = "entry=infos.emplace(id,std::move(info)).first;"
    code = replace(code, marker, """if (sighting_on && info->player != me && node->trail->previous) {
                    auto captures = sighting_captures(observation(node->trail->previous->position,!me),
                                                      observation(node->board,!me),list,!me);
                    if (!captures.empty()) {
                        info->sighting = std::make_unique<Info::SightingModel>();
                        info->sighting->captures = std::move(captures);
                        info->mix_sighting();
                        ++sighting_bound;
                    }
                }
                """ + marker)
    # Reset before constructing the roots so constructions count toward the current turn.
    marker = "        construct(belief,history);"
    code = replace(code, marker, """        sighting_lines.clear();
        sighting_bound = sighting_replies = sighting_answers = 0;
""" + marker)
    code = replace(code, "        int completed=0;", """        sighting_fixed = rounds != 0;
        sighting_setup_end = loop_end;
        int completed=0;""")
    code = replace(code, "NodePtr node;bool biased=false;", "NodePtr node;bool biased=false;int kind=0;")
    marker = "            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);"
    code = replace(code, marker, "            if(sighting_on)node=sighting_target(attempt,kind);\n            if(!node){\n"+marker)
    code = replace(code, "if(node->terminal||node->expanding)return;\n        }\n        if(expand(node,evaluator)&&biased){",
                   """if(node->terminal||node->expanding)return;
            }
        }
        const bool published=expand(node,evaluator);
        if(published && kind){
            std::lock_guard<std::mutex> guard(mutex);
            if(kind==1)++sighting_replies; else ++sighting_answers;
        }
        if(published && biased){""")
    marker = 'm.set("positions",belief.states.size());'
    code = replace(code, marker, """if(sighting_on){
            m.set("sightingBindings",sighting_bound);
            m.set("sightingLines",sighting_lines.size());
            m.set("sightingReplies",sighting_replies);
            m.set("sightingAnswers",sighting_answers);
            if(const char* test=std::getenv("FOGITOS_REPORT_SIGHTING_MOVE")){
                size_t seen=0, expanded=0;
                for(const auto& line:sighting_lines)if(uci(actual->actions[line.root_action])==test){
                    ++seen;expanded+=!line.reply->children.empty();
                }
                m.set("testedLines",seen);m.set("testedExpanded",expanded);
            }
        }
        """ + marker)
    h.write_text(code)
    b = src/"brain.cpp"
    marker = "                        auto result=bot->search->solve"
    b.write_text(replace(b.read_text(),marker,"""                        const char* sighting=std::getenv("FOGITOS_SIGHTING");
                        bot->search->sighting_on=role=="candidate" && sighting && std::string(sighting)=="1";
"""+marker))
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", b, "-o", out/"brain"],check=True)
