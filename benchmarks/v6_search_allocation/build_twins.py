"""Build v6 with opt-in expansion of the missing side of a reply comparison."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    src = out / "sources"
    shutil.copytree(base, src)
    shutil.copyfile(HERE / "twin_replies.inc", src / "twin_replies.inc")
    header = src / "search.hpp"
    s = replace(header.read_text(), "    void expand_once(", '    #include "twin_replies.inc"\n    void expand_once(')
    s = replace(s, "NodePtr node;bool biased=false;", "NodePtr node;bool biased=false, twin=false, hidden=false;")
    marker = "            while(!node->children.empty()){"
    s = replace(s, "node=g.roots[draw(g.chance,random)].node;\n" + marker, """node=g.roots[draw(g.chance,random)].node;
            if (twin_locked && (twin_mode == TwinMode::SameView || twin_mode == TwinMode::IgnoreVisibility)
                && (attempt % 8 == 0 || attempt % 8 == 5)) {
                ++twin_attempts;
                twin = select_twin(node, hidden);
            }
""" + marker)
    s = replace(s, "        if(expand(node,evaluator)&&biased){", """        const bool published = expand(node,evaluator);
        if (published && twin) {
            std::lock_guard<std::mutex> guard(mutex);
            ++twin_published;
            if (hidden) ++twin_hidden;
        }
        if(published && biased){""")
    s = replace(s, 'construct(belief,history);phase="solve";', '''twin_locked=false;twin_attempts=twin_published=twin_hidden=0;
        construct(belief,history);phase="solve";''')
    s = replace(s, "                    completed++;record_support();", """                    completed++;record_support();
                    if (completed == 8 && twin_mode != TwinMode::Off) lock_twin_actions();""")
    s = replace(s, 'm.set("recallEntries",recall.links.size());',
                'm.set("recallEntries",recall.links.size());\n        if(twin_mode!=TwinMode::Off) twin_metrics(m);')
    header.write_text(s)
    main = src / "brain.cpp"
    s = replace(main.read_text(), "        Fallback fallback", """        Search::TwinMode twins=Search::TwinMode::Off;
        if (role=="candidate") {
            const char* raw=std::getenv("FOW_RESEARCH_TWIN_REPLIES");
            std::string mode=raw?raw:"off";
            if(mode=="same") twins=Search::TwinMode::SameView;
            else if(mode=="blind") twins=Search::TwinMode::IgnoreVisibility;
            else if(mode=="observe") twins=Search::TwinMode::Observe;
            else if(mode!="off") throw std::runtime_error("unknown twin reply mode");
        }
        Fallback fallback""")
    s = replace(s, "                        int rounds=prefix?4:opt.rounds;", """                        bot->search->twin_mode=prefix?Search::TwinMode::Off:twins;
                        bot->search->twin_audit=std::getenv("FOW_RESEARCH_TWIN_AUDIT")!=nullptr;
                        int rounds=prefix?4:opt.rounds;""")
    main.write_text(s)
    binary = out / "brain"
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",binary], check=True)
    return binary
