"""Build on the frozen targeted-mobility sources and run tactical contracts."""
import json
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MOBILITY = ROOT/"results/sketch5-v7-pressure-gate-2026-11-22-v1"
PREDICTOR = ROOT/"results/sketch5-v7-private-reply-expansion-2026-11-22-v1/sources/private_reply.hpp"


def build(unused, out):
    src = out/"sources"
    shutil.copytree(MOBILITY/"sources", src)
    shutil.copy(PREDICTOR, src)
    for name in ("reply.hpp", "choice.inc"):
        shutil.copy(HERE/name, src)
    search = src/"search.hpp"
    code = replace(search.read_text(), "struct PRM {",
                   '#include "private_reply.hpp"\n#include "reply.hpp"\nstruct PRM {')
    code = replace(code, '#include "mobility.inc"', '#include "mobility.inc"\n#include "choice.inc"')
    marker = '        m.set("positions",belief.states.size());'
    code = replace(code, marker, '''        static const bool traps=std::getenv("FOGITOS_HIDDEN_REPLY") &&
            std::string(std::getenv("FOGITOS_HIDDEN_REPLY"))=="1";
        if(traps) {
            const size_t revised=hidden_reply_choice(choice,weighted,weights,m);
            if (revised!=choice) {
                choice=revised;
                std::fill(played.begin(),played.end(),0.);
                played[choice]=1.;
            }
        }
'''+marker)
    search.write_text(code)
    flags = ["c++","-O3","-std=c++17","-pthread"]
    subprocess.run([*flags, src/"brain.cpp", "-o", out/"brain"], check=True)
    probe = out/"tactical-contract.cpp"
    probe.write_text((src/"brain.cpp").read_text().split("int main(",1)[0]+(HERE/"contract.inc").read_text())
    subprocess.run([*flags,"-I",src,probe,"-o",out/"tactical-contract"],check=True)
    result = subprocess.run([out/"tactical-contract"],text=True,capture_output=True,check=True)
    (out/"tactical-contract.json").write_text(json.dumps(json.loads(result.stdout),indent=2)+"\n")
