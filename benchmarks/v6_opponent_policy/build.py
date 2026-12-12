"""Build an opt-in forecast-constrained copy of the submitted v6 worker."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

SHA="1db398b45bef2a33a9c0ef9c168c11c612d0a7bd8d9a97da7106e563def3c451"


def build(parent, book, out):
    assert hashlib.sha256(book.read_bytes()).hexdigest()==SHA
    src=out/"sources"
    shutil.copytree(parent/"sources",src)
    shutil.copyfile(Path(__file__).with_name("forecast.hpp"),src/"forecast.hpp")
    book_rows=[]
    for entry in json.loads(book.read_bytes())["entries"]:
        side,*events=entry["history"]
        fields=[side,str(len(events)),*events]
        for move in entry["legal"]:
            fields.extend([move,str(entry["counts"].get(move,0))])
        book_rows.append(" ".join(fields))
    (src/"frozen_policy.hpp").write_text('static constexpr char opponent_table[] = R"FOW(\n'
                                       +'\n'.join(book_rows)+'\n)FOW";\n')
    h=src/"search.hpp"
    s=replace(h.read_text(),"struct PRM {",'#include "forecast.hpp"\n#include "frozen_policy.hpp"\nstruct PRM {')
    s=replace(s,"    uint64_t visits=0;",'''    struct Mixture { Vec empirical, residual; };
    std::unique_ptr<Mixture> model;
    void mix() {
        model->residual=rm.strategy;
        for(size_t i=0;i<rm.strategy.size();++i)
            rm.strategy[i]=.5*(model->residual[i]+model->empirical[i]);
    }
    void learn(const Vec& utility) {
        if(model) rm.strategy=model->residual;
        rm.observe(utility);
        if(model) mix();
    }
    uint64_t visits=0;''')
    s=replace(s,"if(update)info.rm.observe(entry.utility);","if(update)info.learn(entry.utility);")
    s=replace(s,"    size_t min_worlds;","    std::unique_ptr<OpponentForecasts> forecasts;\n    size_t min_worlds;")
    s=replace(s,"min_worlds(worlds){}",'''min_worlds(worlds){
            const char* flag=std::getenv("FOW_EXACT_OPPONENT_POLICY");
            if(flag && std::string(flag)=="1"){
                forecasts=std::make_unique<OpponentForecasts>();
                forecasts->load(recall,me,opponent_table);
            }
        }''')
    s=replace(s,"entry=infos.emplace(id,std::move(info)).first;",'''if(forecasts && info->player!=me){
                    auto probabilities=forecasts->distribution(id.second,list);
                    if(!probabilities.empty()){
                        info->model=std::make_unique<Info::Mixture>();
                        info->model->empirical=std::move(probabilities);info->mix();
                    }
                }
                entry=infos.emplace(id,std::move(info)).first;''')
    s=replace(s,'m.set("positions",belief.states.size());','if(forecasts)m.set("opponentPolicyBindings",forecasts->bindings);\n        m.set("positions",belief.states.size());')
    h.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
