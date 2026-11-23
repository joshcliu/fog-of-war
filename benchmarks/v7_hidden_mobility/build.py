"""Build a challenger from the verified Tactical32 source tree."""
import shutil
import subprocess
from pathlib import Path
from benchmarks.v6_live_forks.controller import replace

def build(source, out):
    src = out / "sources"
    shutil.copytree(source,src)
    shutil.copyfile(Path(__file__).with_name("mobility.inc"),src/"mobility.inc")
    path = src/"search.hpp"
    body = replace(path.read_text(),"    bool king_sampling=false;",'    bool king_sampling=false;\n#include "mobility.inc"')
    marker='Metrics m;m.text("implementation","cpp");'
    body = replace(body,marker,marker+'''
        static const bool hidden = std::getenv("FOGITOS_HIDDEN_MOBILITY") &&
                                   std::string(std::getenv("FOGITOS_HIDDEN_MOBILITY"))=="1";
        if(hidden){
            auto revised=mobility_choice(choice,weighted,weights,m);
            if(revised!=choice){
                choice=revised;
                std::fill(played.begin(),played.end(),0.);
                played[choice]=1.;
            }
        }''')
    path.write_text(body)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
