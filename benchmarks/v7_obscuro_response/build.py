"""Freeze the held-out-qualified Obscuro response head into the existing attack search."""
import json
from pathlib import Path
import shutil
import subprocess
from benchmarks.v7_hidden_reply.build import ROOT, replace

HERE=Path(__file__).resolve().parent
PARENT=ROOT/"results/sketch5-v7-hidden-reply-field-2026-11-23-v1"

def build(unused,out):
    src=out/"sources";shutil.copytree(PARENT/"sources",src)
    parsed=json.loads((HERE/"models.json").read_text())["obscuro"]
    header=['#pragma once']
    for key in ("b","mu","sd"):
        header.append(f'inline constexpr double response_{key}[]={{'+','.join(map(repr,parsed[key]))+'};')
    header.append('''inline double obscuro_response_probability(const response_model::Features& f) {
        double odds=response_b[0];
        for(size_t i=0;i<f.size();++i) odds+=response_b[i+1]*(f[i]-response_mu[i])/response_sd[i];
        return 1./(1.+std::exp(-std::clamp(odds,-40.,40.)));
    }''')
    (src/"response_weights.hpp").write_text("\n".join(header)+"\n")
    shutil.copy(HERE/"features.hpp",src)
    s=src/"search.hpp"
    s.write_text(replace(s.read_text(),'#include "reply.hpp"','#include "reply.hpp"\n#include "features.hpp"\n#include "response_weights.hpp"'))
    choice=src/"choice.inc"
    code=replace(choice.read_text(),'const auto proposal=hidden_reply::assess(child.board);\n            const double contribution=mass[i]*proposal.mass;',
        '''std::string likely;
            const auto descriptor=response_model::describe(root.board,actual->actions[shortlist[j]],child.board,&likely);
            const double probability=descriptor.eligible ? obscuro_response_probability(descriptor.features) : 0.;
            const double contribution=mass[i]*probability;''')
    code=replace(code,'replies[j]=proposal.likeliest;', 'replies[j]=likely;')
    choice.write_text(replace(code,'log.flag("hiddenReplyAttempt",true);',
                             'log.flag("hiddenReplyAttempt",true); log.flag("obscuroResponse",true);'))
    flags=["c++","-O3","-std=c++17","-pthread"]
    subprocess.run([*flags,src/"brain.cpp","-o",out/"brain"],check=True)
    main=(src/"brain.cpp").read_text().split("int main(",1)[0]
    probe=out/"response-probe.cpp";probe.write_text(main+'''
int main() {
    initialize();std::cout<<std::setprecision(17);
    std::string s; while(std::getline(std::cin,s)) {
        std::istringstream in(s);response_model::Features x;
        for(double& value:x)if(!(in>>value))return 1;
        std::cout<<obscuro_response_probability(x)<<"\\n";
    }
}''')
    subprocess.run([*flags,"-I",src,probe,"-o",out/"response-probe"],check=True)
    data=json.loads((HERE/"parity.json").read_text())
    stdin="".join(" ".join(map(str,r["x"]))+"\n" for r in data)
    res=subprocess.run([out/"response-probe"],text=True,input=stdin,capture_output=True,check=True)
    vals=[float(p) for p in res.stdout.split()]
    assert len(vals)==len(data)
    errors=[abs(v-r["p"]) for v,r in zip(vals,data)];assert max(errors)<1e-12
    (out/"response-parity.json").write_text(json.dumps(dict(examples=len(vals),maxAbsoluteError=max(errors)))+"\n")
