"""Stage a default-off opponent history experiment over immutable submitted V6 sources."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace


def build(out):
    src = out / "sources"
    shutil.copytree(BASE, src)
    shutil.copyfile(Path(__file__).with_name("siblings.hpp"), src / "siblings.hpp")
    header = src / "search.hpp"
    text = replace(header.read_text(), "    explicit Root(NodePtr n)",
                   "    std::optional<Hist> gadget_history;\n    explicit Root(NodePtr n)")
    text = replace(text, "class Search {", '#include "siblings.hpp"\nclass Search {')
    text = replace(text, "    bool paper_v2=false;", "    SiblingSearch siblings;\n    bool paper_v2=false;")
    text = replace(text, '        if(next.empty())throw', '''        if(siblings.mode != SiblingSearch::disabled) {
            siblings.witnesses = siblings.discover(next, me, recall, hard_deadline);
            for(const auto& w : siblings.witnesses) {
                auto it = std::find_if(next.begin(), next.end(), [&](const Root& r) {
                    return r.fresh && r.node->histories[me] == history && r.node->board == w.factual;
                });
                if(it == next.end() || w.own_history == history) throw std::runtime_error("invalid sibling");
                auto factual = it->node;
                auto h = factual->histories;
                const auto group = h[!me];
                h[me] = w.own_history;
                if(siblings.mode == SiblingSearch::separate)
                    h[!me] = recall.append(group, "disclosed:" + to_fen(w.alternative));
                Root sibling(leaf(w.alternative,h));
                sibling.counter_reach = it->counter_reach / 3.;
                sibling.gadget_history = group;
                siblings.attached.emplace_back(factual,sibling.node);
                next.push_back(std::move(sibling));
            }
        }
        if(next.empty())throw''')
    text = replace(text, "grouped.emplace(r.node->histories[!me],groups.size())",
                   "grouped.emplace(r.gadget_history.value_or(r.node->histories[!me]),groups.size())")
    text = replace(text, 'm.set("positions",belief.states.size());',
                   'siblings.report(m); m.set("positions",belief.states.size());')
    header.write_text(text)
    cpp = src / "brain.cpp"
    text = replace(cpp.read_text(), "        bool empty=false;", '''        SiblingSearch::Mode mode=SiblingSearch::disabled;
        if(role=="candidate" && std::getenv("FOW_OPPONENT_SIBLINGS")) {
            std::string option=std::getenv("FOW_OPPONENT_SIBLINGS");
            if(option=="shared") mode=SiblingSearch::shared;
            else if(option=="separate") mode=SiblingSearch::separate;
            else throw std::runtime_error("unknown opponent sibling mode");
        }
        const size_t first=std::getenv("FOW_SIBLING_FIRST")?std::stoull(std::getenv("FOW_SIBLING_FIRST")):1;
        const bool audit=std::getenv("FOW_SIBLING_AUDIT")!=nullptr;
        bool empty=false;''')
    text = replace(text, '            if(actual!="-"){', '''            if(bot && mode!=SiblingSearch::disabled) {
                const auto active = seq>=first && !empty && actual!="-" && forced=="-" ? mode : SiblingSearch::disabled;
                bot->search->siblings.begin(bot->belief,bot->history,actual,
                    opt.seed ^ (uint64_t(seq)*0x9e3779b97f4a7c15ULL),active,!opt.rounds,audit);
            }
            if(actual!="-"){''')
    text = replace(text, '            Metrics m;std::string choice="-";',
                   '''            if(bot && bot->search->siblings.mode!=SiblingSearch::disabled)
                bot->search->siblings.views=views;
            Metrics m;std::string choice="-";''')
    cpp.write_text(text)
    binary = out / "brain"
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", cpp, "-o", binary], check=True)
    return binary
