"""Build the hidden-own-history experiment from the frozen RC1 worker."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock.study import sha
from benchmarks.rc1_reply_posterior.integration import replace


def build(parent, out):
    src = out / "sources"
    src.mkdir()
    for name, digest in json.loads((parent / "build.json").read_text())["sources"].items():
        assert sha(parent / "sources" / name) == digest
        shutil.copyfile(parent / "sources" / name, src / name)
    shutil.copyfile(HERE / "chance.hpp", src / "chance.hpp")
    path = src / "search.hpp"
    code = replace(path.read_text(), '#include "threat_search.hpp"', '#include "threat_search.hpp"\n#include "chance.hpp"')
    code = replace(code, '    bool king_sampling=false;', '''    int history_mode=0;
    size_t history_groups=0;
    double history_tv=0., history_before=0., history_after=0.;
    bool king_sampling=false;''')
    code = replace(code, '        Vec y,coverage;', '''        std::vector<HistoryChange> history_changes;
        history_groups=0; history_tv=0.; history_before=0.; history_after=0.;
        Vec y,coverage;''')
    anchor = '            g.chance=normalized(std::move(g.chance));'
    code = replace(code, anchor, anchor + '''
            if(history_mode){
                HistoryChange change;
                if(g.roots.size()>1){
                    std::vector<Hist> histories;
                    for(const auto& r:g.roots) histories.push_back(r.node->histories[me]);
                    change=hidden_history_chance(g.chance,histories,history,history_mode==2);
                }
                history_changes.push_back(change);
            }''')
    anchor = '        selector=std::make_shared<Info>'
    code = replace(code, anchor, '''        for(size_t i=0;i<history_changes.size();++i){
            const auto& change=history_changes[i];
            history_groups+=change.classes>1;
            history_tv+=groups[i].prior*change.variation;
            history_before+=groups[i].prior*change.hidden_before;
            history_after+=groups[i].prior*change.hidden_after;
        }
''' + anchor)
    anchor = '        if(king_sampling)m.text("rootSampling","king");'
    code = replace(code, anchor, '''        if(history_mode){
            m.set("historyMode",history_mode);m.set("historyGroups",history_groups);
            m.set("historyTV",history_tv);m.set("historyBefore",history_before);m.set("historyAfter",history_after);
        }
''' + anchor)
    path.write_text(code)
    path = src / "brain.cpp"
    code = replace(path.read_text(), '        bool empty=false;', '''        const char* mode_text=std::getenv("FOGITOS_HISTORY_MODE");
        const char* turn_text=std::getenv("FOGITOS_HISTORY_TURN");
        int history_mode=mode_text?std::stoi(mode_text):0;
        size_t history_turn=turn_text?std::stoull(turn_text):0;
        if(history_mode<0 || history_mode>2)throw std::runtime_error("invalid history mode");
        bool empty=false;''')
    anchor = '                        int rounds=prefix?4:opt.rounds;'
    code = replace(code, anchor, '''                        bot->search->history_mode=(!history_turn||seq==history_turn)?history_mode:0;
''' + anchor)
    path.write_text(code)
    shutil.copyfile(HERE / "contracts.cpp", src / "contracts_history.cpp")
    for name, binary in (("brain.cpp", "brain"), ("contracts_history.cpp", "contracts")):
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", src/name, "-o", out/binary], check=True)
    subprocess.run([out/"contracts"], check=True)
