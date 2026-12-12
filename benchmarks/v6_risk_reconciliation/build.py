from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    for name in ("risk.hpp", "decision.inc"):
        shutil.copy(HERE / name, sources / name)
    path = sources / "search.hpp"
    code = replace(path.read_text(), '#include "sampling.hpp"', '#include "sampling.hpp"\n#include "risk.hpp"')
    code = replace(code, '    bool king_sampling=false;', '#include "decision.inc"\n    bool king_sampling=false;')
    code = replace(code, '        double loop_end=std::min(constructed+seconds,deadline)',
                   '''        bool survey = (risk_mode=="shadow" || risk_mode=="on") && belief.states.size()>1;
        double reserve = survey ? std::min(.020, seconds*.1) : 0.;
        seconds-=reserve;
        double loop_end=std::min(constructed+seconds,deadline)''')
    code = replace(code, '        Metrics m;m.text("implementation","cpp");', '''        Metrics m;m.text("implementation","cpp");
        if(survey) {
            size_t proposal=reconcile(belief,weighted,weights,choice,reserve,m);
            if(risk_mode=="on" && proposal!=choice) {
                choice=proposal;
                played.assign(played.size(),0.); played[choice]=1.;
            }
        }''')
    path.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", sources/"brain.cpp", "-o", out/"brain"], check=True)
