"""Build a staged V6 with an optional board-relative risk adjustment at the current root."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    path = sources / "search.hpp"
    code = replace(path.read_text(), "using WeightedRoots=", (HERE / "moments.inc").read_text() + "\nusing WeightedRoots=")
    code = replace(code, "bool update=true,double deadline=infinity) {",
                   "bool update=true,double deadline=infinity, RootOpportunity* spread=nullptr) {")
    code = replace(code, "            auto [it,inserted]=indices.emplace",
                   "            if(spread && spread->target==&info) spread->add(action_values,reach);\n"
                   "            auto [it,inserted]=indices.emplace")
    code = replace(code, "        if(update)info.rm.observe(entry.utility);",
                   """        if(update) {
            if(spread && spread->target==&info) info.rm.observe(spread->adjusted(entry.utility));
            else info.rm.observe(entry.utility);
        }""")
    code = replace(code, "    double previous_value=", """    const bool price_spread = [] {
        const char* setting=std::getenv("FOW_OPPORTUNITY_SPREAD");
        return setting && std::string(setting)=="1";
    }();
    uint64_t adjusted_passes=0, changed_leaders=0;
    double largest_penalty=0.;
    double previous_value=""")
    code = replace(code, "        cfr_pass(weighted_roots(true),me,me,true,hard_deadline);",
                   """        if(price_spread) {
            RootOpportunity spread(actual.get());
            cfr_pass(weighted_roots(true),me,me,true,hard_deadline,&spread);
            if(spread.largest_penalty>1e-12) ++adjusted_passes;
            if(spread.leader_changed) ++changed_leaders;
            largest_penalty=std::max(largest_penalty,spread.largest_penalty);
        } else cfr_pass(weighted_roots(true),me,me,true,hard_deadline);""")
    code = replace(code, '        construct(belief,history);phase="solve";',
                   '        adjusted_passes=changed_leaders=0;largest_penalty=0.;\n'
                   '        construct(belief,history);phase="solve";')
    code = replace(code, '        m.set("recallEntries",recall.links.size());', '''        m.flag("opportunitySpread",price_spread);
        m.set("spreadPasses",adjusted_passes);m.set("spreadLeaderChanges",changed_leaders);
        m.set("maxSpreadPenalty",largest_penalty);
        m.set("recallEntries",recall.links.size());''')
    path.write_text(code)
    binary = out / "brain"
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", sources/"brain.cpp", "-o", binary], check=True)
    fixture = out / "moment-check"
    subprocess.run(["c++", "-std=c++17", "-O2", HERE/"moment_check.cpp", "-o", fixture], check=True)
    subprocess.run([fixture],check=True)
    return binary
