"""Add independent model and search snapshots to a copy of the frozen v7 sources."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    shutil.copyfile(HERE / "placement_snapshot.hpp", sources / "placement_snapshot.hpp")
    shutil.copyfile(HERE.parent / "v6_forced_pairs/pair.hpp", sources / "pair.hpp")
    header = (HERE.parent / "v6_live_forks/snapshot.hpp").read_text()
    header = replace(header, "namespace lab {", '#include "placement_snapshot.hpp"\nnamespace lab {')
    header = replace(header, "bool empty){\n    DIR* dir", "bool empty,std::unique_ptr<PlacementClient>& client){\n    DIR* dir")
    header = replace(header, "    const pid_t child=fork();", "    PlacementImage image(client,agent);\n    const pid_t child=fork();")
    header = replace(header, "    if(agent)for(auto& e:agent->evaluators)e->restart();",
                     "    image.restore(client,agent);\n    if(agent)for(auto& e:agent->evaluators)e->restart();")
    (sources/"snapshot.hpp").write_text(header)
    brain = sources/"brain.cpp"
    code = replace(brain.read_text(), "int main(", '#include "snapshot.hpp"\n#include "pair.hpp"\nint main(')
    code = replace(code, "bool empty=false;", 'bool empty=false; std::string last_feedback="-";')
    code = replace(code, 'if(actual!="-"){', 'last_feedback=actual;\n            if(actual!="-"){')
    code = replace(code, "            size_t seq,count;", '''            if(line.rfind("LABSNAP ",0)==0){
                lab::snapshot(line.substr(8),bot.get(),fallback,empty,model);
                continue;
            }
            if(line=="LABMODELREPLAY" && model){
                lab::PlacementImage image(model,bot.get());
                image.restore(model,bot.get());
                std::cout<<"{\\"events\\":"<<image.events.size()<<",\\"probes\\":"<<image.probes.size()<<"}"<<std::endl;
                continue;
            }
            if(line.rfind("LABSTREAM ",0)==0){
                lab::future_stream(bot.get(),fallback,std::stoull(line.substr(10)));
                continue;
            }
            if(line=="LABACTUAL"){
                std::cout<<"{\\"actual\\":"<<quote(last_feedback)<<"}"<<std::endl;
                continue;
            }
            size_t seq,count;''')
    brain.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", brain, "-o", out / "brain"], check=True)
