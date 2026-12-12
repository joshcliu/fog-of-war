"""Stage an independent build of the submitted v6 solver with an opt-in opening prior."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base,out):
    src = out/"sources"
    shutil.copytree(base,src)
    path = src/"search.hpp"
    code = replace(path.read_text(), "inline double value_visit", (HERE/"posterior.inc").read_text()+"\ninline double value_visit")
    code = replace(code, "    bool king_sampling=false;", "    OpeningPosterior opening;\n    bool king_sampling=false;")
    code = replace(code, "        selector=std::make_shared<Info>", "        opening.adjust(groups,me,history,previous_value);\n        selector=std::make_shared<Info>")
    code = replace(code, '        m.set("positions",belief.states.size());', '''        m.flag("openingKey",opening.matched);
        m.set("openingBoardMass",opening.represented);m.set("openingMassMoved",opening.transfer);
        m.set("openingMatchedRoots",opening.roots_matched);
        m.set("positions",belief.states.size());''')
    path.write_text("#include <fstream>\n"+code)
    path = src/"brain.cpp"
    code = replace(path.read_text(), "        bool empty=false;", '        std::string private_key=side?"w":"b";\n        bool empty=false;')
    code = replace(code,"                auto started=now();",'''                auto started=now();
                if(seq<=4 && !bot->search->opening.tables.empty()){
                    if(actual!="-") private_key+="|a:"+actual;
                    for(const auto& v:views) private_key+="|o:"+v;
                    bot->search->opening.key=private_key;
                }else bot->search->opening.key.clear();''')
    path.write_text(code)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",str(path),"-o",str(out/"brain")],check=True)
    return out/"brain"

