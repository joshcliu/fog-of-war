"""Insert the qualified clock rule after native tree construction in a study-only v7 build."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace


def build(base, out, calibration):
    source = out / "sources"
    shutil.copytree(base, source)
    # All nine learned cells qualified by game count. Refuse a silent retrain or fallback.
    reserves = []
    for phase in ("early", "middle", "late"):
        row = [calibration[phase + "-" + size] for size in ("small", "medium", "large")]
        assert all(v["games"] >= 20 for v in row)
        reserves.append("{" + ", ".join(repr(v["reserve"]) for v in row) + "}")
    coeffs = "{" + ", ".join(reserves) + "}"
    header = Path(__file__).with_name("bank_budget.hpp").read_text()
    (source / "bank_budget.hpp").write_text(replace(header, "/* calibrated reserves */", coeffs))
    search = source / "search.hpp"
    code = replace(search.read_text(), '#include "client.hpp"', '#include "client.hpp"\n#include "bank_budget.hpp"')
    code = replace(code, "    bool me;\n    Recall& recall;", "    BankBudget spending;\n    bool me;\n    Recall& recall;")
    code = replace(code, "        double loop_end=", """        const double base_loop=seconds;
        const bool budgeted=spending.turn>0 && !rounds;
        double reserve=0., added=0.;
        if(budgeted){
            reserve=spending.reserve(belief.states.size());
            added=spending.extra(reserve, constructed-start, seconds);
            seconds+=added/1.1;
        }
        double loop_end=""")
    code = replace(code, '        m.set("positions",belief.states.size());', '''        if(budgeted){
            m.set("clockReserve",reserve);m.set("clockAdded",added);m.set("clockBaseLoop",base_loop);
        }
        m.set("positions",belief.states.size());''')
    search.write_text(code)
    brain = source / "brain.cpp"
    code = replace(brain.read_text(), "        Fallback fallback", """        const char* bank_mode=std::getenv("FOGITOS_BANK_RESERVE");
        if(bank_mode && std::string(bank_mode)!="on" && std::string(bank_mode)!="off")
            throw std::runtime_error("Unknown bank reserve mode");
        const bool bank_enabled=bank_mode && std::string(bank_mode)=="on";
        Fallback fallback""")
    code = replace(code, "                        auto result=bot->search->solve", """                        bot->search->spending={};
                        if(bank_enabled && !prefix && !rounds)bot->search->spending={seq,bank,elapsed};
                        auto result=bot->search->solve""")
    brain.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(brain), "-o", str(out / "brain")], check=True)
