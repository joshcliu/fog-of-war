"""Attach a private observation forecaster to the qualified v7 preparation worker."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v7_opening_clocks import branch_playing as parent
from benchmarks.v7_opening_clocks.forecast_table import EXPORT

base = parent.base
HERE = Path(__file__).resolve().parent


def build(out):
    release = base.read(base.ROOT / "submission/selected/current.json")
    build_record = base.read(parent.OUT / "build.json")
    original = base.read(parent.SRC / "build.json")
    assert release["arenaVersion"] == 7 and release["sha256"] == original["archive"]
    assert base.hash_file(base.ROOT / release["archive"]) == original["archive"]
    assert base.hash_file(parent.OUT / "pristine") == original["pristine"]
    assert base.hash_file(base.ENGINE) == original["stockfish"]
    assert base.hash_file(Path(base.player.__file__)) == build_record["supervisor"]
    for name, digest in original["model"].items():
        assert base.hash_file(base.MODEL / name) == digest
    for file, digest in build_record["packagedInference"].items():
        assert base.hash_file(parent.SRC / "inference" / file) == digest
    for name, digest in build_record["sources"].items():
        assert base.hash_file(parent.OUT / "sources" / name) == digest
    for name, key in (("obscuro","adaptive"),("stockfish14","adaptiveEngine")):
        assert base.hash_file(parent.ADAPTIVE / "reference/assets" / name) == build_record[key]
    assert base.hash_file(base.ROOT / "vendor/mit-starter/baseline.py") == build_record["starter"]
    audit = base.read(EXPORT / "table-audit.json")
    assert audit["validationDecisions"] == 573 and base.hash_file(EXPORT / "branches.tsv") == audit["sha256"]
    src = out / "sources"
    shutil.copytree(parent.OUT / "sources", src)
    shutil.copy2(parent.OUT / "pristine", out / "pristine")
    shutil.copyfile(EXPORT / "branches.tsv", out / "branches.tsv")
    shutil.copyfile(HERE / "opening_forecast.hpp", src / "opening_forecast.hpp")
    target = src / "brain.cpp"
    code = base.replace(target.read_text(), '#include "belief.cpp"', '#include "opening_forecast.hpp"\n#include "belief.cpp"')
    code = base.replace(code, 'if(setting!="off" && setting!="split" && setting!="late")', '''const bool forecast=setting=="forecast";
        OpeningForecast book;
        if(forecast && role=="candidate")book.load(std::getenv("FOGITOS_BRANCH_TABLE"));
        std::string seen=side?"white":"black";
        if(!forecast && setting!="off" && setting!="split" && setting!="late")''')
    code = base.replace(code, 'if(actual!="-"){', '''if(actual!="-"){
                if(forecast && seq<=8)seen+="/"+actual+"/";''')
    code = base.replace(code, "views.push_back(view);", "views.push_back(view);\n                if(forecast && seq<=8)seen+=view;")
    code = base.replace(code, 'if(model)model->events.push_back(forced);',
                        'if(model)model->events.push_back(forced);\n                    if(forecast && seq<=8)seen+="/"+forced+"/";')
    code = base.replace(code, 'prepare_enabled=active && setting=="split";', 'prepare_enabled=active && (setting=="split" || forecast);')
    code = base.replace(code, '''                                if(tree.prepare_enabled){''', '''                                bool prepare=tree.prepare_enabled;
                                tree.filter_forecast=forecast;
                                if(forecast){
                                    const auto prediction=book.predict(seen,side,seq,choice,views.at(views.size()-1),
                                                                       tree.forecast_middle,tree.forecast_next);
                                    m.text("forecastPrediction",prediction);
                                    prepare=prediction!="!";
                                }
                                if(prepare){''')
    code = base.replace(code, 'tree.prepare_branches(bot->history,result.first,m,deadline);',
                        'tree.prepare_branches(bot->history,result.first,m,deadline,previous+.60);')
    target.write_text(code)
    target = src / "branch_preparation.inc"
    code = base.replace(target.read_text(), "    bool prepare_enabled", 
                        "    bool filter_forecast=false;\n    std::string forecast_middle, forecast_next;\n    bool prepare_enabled")
    code = base.replace(code, "Metrics& metrics, double deadline)", "Metrics& metrics, double deadline, double budget_end)")
    code = base.replace(code, "started + .60", "filter_forecast ? budget_end : started + .60")
    code = base.replace(code, "auto collect = [&](const NodePtr& parent) {", '''auto collect = [&](const NodePtr& parent) {
            if(filter_forecast && observation(parent->board,me)!=forecast_middle)return;''')
    code = base.replace(code, "const auto id = child->histories[me];", '''if(filter_forecast && observation(child->board,me)!=forecast_next)continue;
                const auto id = child->histories[me];''')
    code = base.replace(code, "for (const auto& p : parents) {", '''for (const auto& p : parents) {
                if(filter_forecast && observation(p->board,me)!=forecast_middle)continue;''')
    target.write_text(code)
    binary = out / "probe"
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(src/"brain.cpp"),"-o",str(binary)],check=True)
    base.save(out/"build.json",dict(archive=original["archive"],pristine=original["pristine"],stockfish=original["stockfish"],
              models=original["model"],parent=base.hash_file(parent.OUT/"build.json"),table=audit,probe=base.hash_file(binary),
              sources={p.name:base.hash_file(p) for p in src.iterdir()},builder=base.hash_file(Path(__file__)),
              referee=base.hash_file(Path(parent.prior.referee.__file__)),supervisor=build_record["supervisor"]))
