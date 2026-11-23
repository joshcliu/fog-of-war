"""Stage the pinned v6 sources and attach an opt-in private placement prior."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    shutil.copyfile(HERE / "client.hpp", sources / "client.hpp")
    shutil.copyfile(HERE / "weighting.inc", sources / "weighting.inc")
    search = sources / "search.hpp"
    code = replace(search.read_text(), '#include "runtime.hpp"', '#include "client.hpp"')
    code = replace(code, "    void construct(const Pool& belief,Hist history) {",
                   '#include "weighting.inc"\n    void construct(const Pool& belief,Hist history) {\n'
                   '        if(placement_client) restore_chance();')
    code = replace(code, "        selector=std::make_shared<Info>(",
                   "        if(placement_client) apply_private_prior(history);\n        selector=std::make_shared<Info>(")
    code = replace(code, "        double loop_end=std::min(constructed+seconds,deadline)",
                   "        if(placement_client) seconds=std::max(.001,seconds-prior_stats.seconds);\n"
                   "        double loop_end=std::min(constructed+seconds,deadline)")
    hook = '        m.set("recallEntries",recall.links.size());'
    code = replace(code, hook, hook + '''
        m.flag("priorEnabled",placement_client!=nullptr);
        m.set("priorDistinct",prior_stats.distinct);
        m.set("priorScored",prior_stats.scored);
        m.set("priorMass",prior_stats.mass);
        m.set("priorTV",prior_stats.variation);
        m.set("priorSeconds",prior_stats.seconds);
        m.flag("priorExpired",prior_stats.expired);
        m.flag("priorInvalid",prior_stats.invalid);
        m.flag("priorTransport",prior_stats.transport);
        if(std::getenv("FOW_PRIOR_AUDIT")){
            m.set("knightC6Before",prior_stats.knight_before);
            m.set("knightC6After",prior_stats.knight_after);
        }''')
    search.write_text(code)
    brain = sources / "brain.cpp"
    code = replace(brain.read_text(), "        Fallback fallback", '''        std::unique_ptr<PlacementClient> model;
        if(role=="candidate" && std::getenv("FOW_PLACEMENT_PRIOR") &&
           std::string(std::getenv("FOW_PLACEMENT_PRIOR"))=="1")
            model=std::make_unique<PlacementClient>(side);
        Fallback fallback''')
    code = replace(code, '            if(actual!="-"){',
                   '            if(actual!="-"){\n                if(model) model->events.push_back(actual);')
    code = replace(code, "                views.push_back(view);",
                   "                views.push_back(view);\n                if(model) model->events.push_back(view);")
    code = replace(code, "                        auto result=bot->search->solve(",
                   "                        bot->search->placement_client=model.get();\n"
                   "                        bot->search->placement_seed=opt.seed;\n"
                   "                        auto result=bot->search->solve(")
    code = replace(code, "                    bot->record_move(parse_move(forced));choice=forced;",
                   "                    bot->record_move(parse_move(forced));choice=forced;\n"
                   "                    if(model) model->events.push_back(forced);")
    brain.write_text(code)
    binary = out / "brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",str(brain),"-o",str(binary)],check=True)
    return binary

