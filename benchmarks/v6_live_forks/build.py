from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]/"results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"


def build(out):
    dest=out/"sources";dest.mkdir()
    for file in BASE.iterdir():
        if file.is_file():shutil.copyfile(file,dest/file.name)
    for name in ("snapshot.hpp","ranking.hpp"):
        shutil.copyfile(HERE/name,dest/name)
    cpp=(dest/"brain.cpp").read_text()
    cpp=replace(cpp,"int main(", '#include "snapshot.hpp"\n#include "ranking.hpp"\nint main(')
    cpp=replace(cpp,"bool empty=false;", "bool empty=false, compare=false;")
    cpp=replace(cpp,"            size_t seq,count;",'''            if(line.rfind("LABSNAP ",0)==0){
                lab::snapshot(line.substr(8),bot.get(),fallback,empty);continue;
            }
            if(line=="LABCOMPARE"){
                compare=true;std::cout<<"{\\"armed\\":true}"<<std::endl;continue;
            }
            size_t seq,count;''')
    cpp=replace(cpp,"std::min(1.,std::max(.01,(bank-elapsed-.5)/2))",
                "std::min(compare?2.:1.,std::max(.01,(bank-elapsed-.5)/2))")
    cpp=replace(cpp,"choice=uci(result.first);m=std::move(result.second);",
                """choice=uci(result.first);m=std::move(result.second);
                        if(compare){
                            double start=now();
                            try{lab::rank_pair(*bot,result.first,m,std::min(deadline,start+.25));}
                            catch(const Deadline&){m.text("teacherStatus","deadline");}
                            m.set("teacherSeconds",now()-start);
                        }""")
    cpp=replace(cpp,'m.set("seq",seq);','compare=false;m.set("seq",seq);')
    (dest/"brain.cpp").write_text(cpp)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",dest/"brain.cpp","-o",out/"brain"],check=True)
