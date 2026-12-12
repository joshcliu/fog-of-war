"""Change only the resolving reach used by the staged search tree."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    path = sources / "search.hpp"
    code = replace(path.read_text(), "    double previous_value=",
                   '    const bool chance_entry = std::getenv("FOW_CHANCE_ENTRY") && '
                   'std::string(std::getenv("FOW_CHANCE_ENTRY"))=="1";\n    double previous_value=')
    expression = "pmax*g.prior*g.enter.strategy[0]+(1-pmax)*selector->rm.strategy[i]"
    code = replace(code, "    void update_reaches() {", """    double ordinary_reach(size_t i) const {
        const auto& g=groups[i];
        return """ + expression + """;
    }
    void update_reaches() {""")
    code = replace(code, "auto& g=groups[i];g.reach=" + expression + ";", """auto& g=groups[i];
            const double ordinary=ordinary_reach(i);
            g.reach=chance_entry ? .5*(g.prior+ordinary) : ordinary;""")
    code = replace(code, '        m.set("recallEntries",recall.links.size());', """        Vec original_group, played_group;
        for(size_t i=0;i<groups.size();++i){
            original_group.push_back(ordinary_reach(i));
            played_group.push_back(groups[i].reach);
        }
        original_group=normalized(std::move(original_group));
        played_group=normalized(std::move(played_group));
        double variation=0.,original_squared=0.,played_squared=0.;
        for(size_t i=0;i<groups.size();++i){
            variation+=.5*std::abs(original_group[i]-played_group[i]);
            original_squared+=original_group[i]*original_group[i];
            played_squared+=played_group[i]*played_group[i];
        }
        m.flag("chanceEntry",chance_entry);
        m.set("entryGroupCount",groups.size());
        m.set("entryMassTV",variation);
        m.set("ordinaryEffectiveGroups",1./original_squared);
        m.set("playedEffectiveGroups",1./played_squared);
        m.set("recallEntries",recall.links.size());""")
    path.write_text(code)
    binary = out / "brain"
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", sources / "brain.cpp", "-o", binary], check=True)
    return binary
