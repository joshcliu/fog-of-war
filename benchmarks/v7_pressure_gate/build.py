"""Compile and verify the fixed private vulnerability forecast in the submitted v7 player."""
from pathlib import Path
import json
import shutil
import subprocess

from benchmarks.v7_hidden_mobility import build as ungated

HERE=Path(__file__).resolve().parent

def weights_header(where):
    model=json.loads((HERE/"models.json").read_text())["rich"]
    lines=["#pragma once"]
    for name,key in (("weights","weight"),("means","mu"),("scales","sd")):
        numbers=", ".join(map(str,model[key]))
        lines.append(f"inline constexpr double pressure_{name}[] = {{{numbers}}};")
    lines.append(f"inline constexpr double pressure_threshold = {model['threshold']};")
    (where/"frozen_weights.hpp").write_text("\n".join(lines)+"\n")
    shutil.copyfile(HERE/"pressure.hpp",where/"pressure.hpp")

def build(source,out):
    ungated.build(source,out)
    src=out/"sources"
    weights_header(src)
    probe=out/"forecast-probe"
    subprocess.run(["c++","-O2","-std=c++17","-I",src,HERE/"probe.cpp","-o",probe],check=True)
    cases=json.loads((HERE/"parity.json").read_text())
    for case in cases:
        packet="".join(" ".join([str(t["turn"]),str(t["positions"]),str(len(t["views"])),*t["views"]])+"\n" for t in case["turns"])
        answers=subprocess.run([probe,case["color"]],input=packet,text=True,capture_output=True,check=True)
        scores=list(map(float,answers.stdout.split()))
        assert len(scores)==len(case["turns"])
        assert all(abs(s-t["probability"])<1e-11 for s,t in zip(scores,case["turns"]))
    path=src/"brain.cpp"
    txt=ungated.replace(path.read_text(),'#include "adaptive.hpp"','#include "adaptive.hpp"\n#include "pressure.hpp"')
    txt=ungated.replace(txt,'        bool empty=false;', '''        bool empty=false;
        const char* setting=std::getenv("FOGITOS_HIDDEN_MOBILITY");
        const bool forecast_enabled=setting && std::string(setting)=="1";
        PressureForecast forecast(side);''')
    txt=ungated.replace(txt,'                if(!empty && now()<deadline){','''                double pressure=0.;
                if(forecast_enabled){
                    forecast.observe(views);
                    if(!views.empty() && seq+int(!side)>1)
                        pressure=forecast.probability(views.back(),seq,current);
                    bot->search->pressure_allowed=pressure>=pressure_threshold;
                }
                if(!empty && now()<deadline){''')
    txt=ungated.replace(txt,'                m.set("beliefSeconds",elapsed);','''                if(forecast_enabled){
                    m.set("opponentLargePoolProbability",pressure);
                    m.flag("pressureForecastActive",pressure>=pressure_threshold);
                }
                m.set("beliefSeconds",elapsed);''')
    path.write_text(txt)
    path=src/"search.hpp"
    txt=ungated.replace(path.read_text(),'    bool king_sampling=false;','    bool pressure_allowed=false;\n    bool king_sampling=false;')
    path.write_text(ungated.replace(txt,"        if(hidden){","        if(hidden && pressure_allowed){"))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
