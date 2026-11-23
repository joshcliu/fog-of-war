"""Build a laboratory worker from the frozen v6 source. Normal turns stay native."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.build import BASE, HERE
from benchmarks.v6_live_forks.controller import replace


def build(out):
    dest = out / "sources"
    shutil.copytree(BASE, dest)
    shutil.copyfile(HERE / "snapshot.hpp", dest / "snapshot.hpp")
    shutil.copyfile(Path(__file__).with_name("pair.hpp"), dest / "pair.hpp")
    path = dest / "brain.cpp"
    cpp = replace(path.read_text(), "int main(", '#include "snapshot.hpp"\n#include "pair.hpp"\nint main(')
    cpp = replace(cpp, "bool empty=false;", 'bool empty=false, report_pair=false; std::string last_feedback="-";')
    cpp = replace(cpp, "            size_t seq,count;", r'''            if(line.rfind("LABSNAP ",0)==0){
                lab::snapshot(line.substr(8),bot.get(),fallback,empty);continue;
            }
            if(line=="LABPAIR"){
                report_pair=true;std::cout<<"{\"armed\":true}"<<std::endl;continue;
            }
            if(line=="LABACTUAL"){
                std::cout<<"{\"actual\":"<<quote(last_feedback)<<"}"<<std::endl;continue;
            }
            if(line=="LABROOTS" && bot){
                lab::private_roots(*bot);continue;
            }
            if(line.rfind("LABSTREAM ",0)==0){
                lab::future_stream(bot.get(),fallback,std::stoull(line.substr(10)));continue;
            }
            size_t seq,count;''')
    cpp = replace(cpp, 'if(actual!="-"){', 'last_feedback=actual;\n            if(actual!="-"){')
    cpp = replace(cpp, 'choice=uci(result.first);m=std::move(result.second);',
                  'choice=uci(result.first);m=std::move(result.second);\n'
                  '                        if(report_pair)lab::alternative(*bot,result.first,m);')
    cpp = replace(cpp, 'm.set("seq",seq);', 'report_pair=false;m.set("seq",seq);')
    path.write_text(cpp)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(path), "-o", str(out / "brain")], check=True)
