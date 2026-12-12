"""Stage a frozen V6 tree and compile the qualified six-ply outcome model into its evaluator."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
MODEL=ROOT/"results/local-v6-king-horizon-2026-11-21-v1/model.json"


def build(base,out):
    model=json.loads(MODEL.read_bytes())
    assert model["features"]==hashlib.sha256((HERE/"geometry.hpp").read_bytes()).hexdigest()
    hold=json.loads(MODEL.with_name("held-out.json").read_bytes())
    assert hold["passed"] and hold["openings"]>=20 and hold["paired95"][0]>0 and hold["logLoss"][1]<hold["logLoss"][0]
    src=out/"sources"
    shutil.copytree(base,src)
    w=model["models"][1]
    assert len(w)==24 and all(map(math.isfinite,w))
    (src/"weights.hpp").write_text("#pragma once\nnamespace king_horizon { constexpr std::array<double,24> weights={"+
                                  ",".join(map(repr,w))+"}; }\n")
    for name in ("geometry.hpp","evaluate.hpp"):
        shutil.copy(HERE/name,src)
    path=src/"runtime.hpp"
    code=replace(path.read_text(),'#include "fog_evaluator.hpp"', '#include "fog_evaluator.hpp"\n#include "evaluate.hpp"')
    code=replace(code,"    uint64_t calls=0",'''    bool horizon_enabled=[] {
        const char* setting=std::getenv("FOW_KING_HORIZON");
        return setting && std::string(setting)=="1";
    }();
    uint64_t horizon_calls=0;
    double horizon_delta=0;
    uint64_t calls=0''')
    code=replace(code,"        for(auto i:unknown){",'''        std::optional<king_horizon::Position> before;
        if(horizon_enabled)before.emplace(board);
        for(auto i:unknown){''')
    code=replace(code,"            if(fog_model)values",'''            if(before) {
                double standard=values[i];
                values[i]=king_horizon::adjust(board,*before,children_[i],standard);
                horizon_calls++;
                horizon_delta+=std::abs(standard-values[i]);
            }
            if(fog_model)values''')
    path.write_text(code)
    path=src/"search.hpp"
    code=replace(path.read_text(),"        hard_deadline=deadline;double start=",'''        for(auto& engine:evaluators){engine->horizon_calls=0;engine->horizon_delta=0;}
        hard_deadline=deadline;double start=''')
    code=replace(code,'        m.set("recallEntries",recall.links.size());','''        uint64_t count=0; double delta=0.;
        for(auto& engine:evaluators){count+=engine->horizon_calls;delta+=engine->horizon_delta;}
        m.flag("kingHorizon",evaluators.front()->horizon_enabled);
        m.set("horizonLeaves",count);m.set("horizonMeanAdjustment",count?delta/count:0.);
        m.set("recallEntries",recall.links.size());''')
    path.write_text(code)
    binary=out/"brain"
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",binary],check=True)
    subprocess.run(["c++","-O2","-std=c++17","-I",src,HERE/"probability_check.cpp","-o",out/"probability-check"],check=True)
    return binary

