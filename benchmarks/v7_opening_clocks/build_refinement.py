"""Extend the running v7 search at an observed policy boundary, retaining both expansion workers."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    source = out / "sources"
    shutil.copytree(base, source)
    shutil.copyfile(Path(__file__).with_name("private_margin.hpp"), source / "private_margin.hpp")
    search = source / "search.hpp"
    code = replace(search.read_text(), '#include "client.hpp"', '#include "client.hpp"\n#include "private_margin.hpp"')
    code = replace(code, "    bool me;\n    Recall& recall;", "    OpeningRefinement* opening_clock=nullptr;\n    bool me;\n    Recall& recall;")
    code = replace(code, "        int completed=0;std::vector<bool> stable;bool seen=false;", """
        const bool eligible=opening_clock && !rounds && seconds>=.5
            && opening_clock->eligible(constructed-start) && deadline-loop_end>2.5;
        const double pilot_end=loop_end;
        std::atomic<double> worker_end{loop_end};
        int first_leader=-1, probe_leader=-1;
        double probe_gap=-1.;
        bool probed=false, extended=false;
        int completed=0;std::vector<bool> stable;bool seen=false;""")
    code = replace(code, "while(!stop&&now()<loop_end)", "while(!stop&&now()<worker_end.load(std::memory_order_relaxed))")
    code = replace(code, "                    completed++;record_support();", """                    completed++;
                    if(eligible && !probed){
                        double t=now();
                        if(first_leader<0 && t>=constructed+seconds*.20 && t<constructed+seconds*.55)
                            first_leader=OpeningRefinement::leader(actual->rm.strategy).first;
                        if(t>=constructed+seconds*.55 && t<pilot_end){
                            auto top=OpeningRefinement::leader(actual->rm.strategy);
                            probe_leader=top.first;probe_gap=top.second;probed=true;
                            extended=opening_clock->grant(first_leader>=0 && first_leader!=probe_leader,probe_gap);
                            if(extended){
                                loop_end=pilot_end+2.;
                                worker_end.store(loop_end,std::memory_order_relaxed);
                                half=constructed+(seconds+2.)/2;
                                stable.clear();seen=false;
                            }
                        }
                    }
                    record_support();""")
    code = replace(code, '        if(king_sampling)m.text("rootSampling","king");', """        if(opening_clock){
            m.flag("clockEligible",eligible);m.flag("clockProbed",probed);m.flag("clockExtended",extended);
            m.set("clockFirstLeader",first_leader);m.set("clockProbeLeader",probe_leader);
            m.set("clockProbeGap",probe_gap);m.set("clockPilotSeconds",seconds);
        }
        if(king_sampling)m.text("rootSampling","king");""")
    search.write_text(code)
    brain = source / "brain.cpp"
    code = replace(brain.read_text(), "        Fallback fallback", """        OpeningRefinement opening_clock;
        if(const char* style=std::getenv("FOGITOS_OPENING_REFINEMENT")){
            const std::string mode=style;
            if(mode=="responsive")opening_clock.mode=OpeningRefinement::Mode::responsive;
            else if(mode=="scheduled")opening_clock.mode=OpeningRefinement::Mode::scheduled;
            else if(mode!="off")throw std::runtime_error("unknown opening refinement mode");
        }
        Fallback fallback""")
    code = replace(code, "                        auto result=bot->search->solve", """                        if(!prefix && opening_clock.mode!=OpeningRefinement::Mode::off){
                            opening_clock.turn=static_cast<int>(seq);opening_clock.bank=bank;
                            opening_clock.belief_seconds=elapsed;bot->search->opening_clock=&opening_clock;
                        }else bot->search->opening_clock=nullptr;
                        auto result=bot->search->solve""")
    brain.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(brain), "-o", str(out/"brain")], check=True)
