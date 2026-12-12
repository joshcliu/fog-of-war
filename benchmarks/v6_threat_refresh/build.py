from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).parent

def build(base,out):
    dest=out/"sources"
    shutil.copytree(base,dest)
    search=dest/"search.hpp"
    code=replace(search.read_text(),"    void construct(const Pool& belief,Hist history) {",
                 (HERE/"refresh.inc").read_text()+(HERE/"audit.inc").read_text()+
                 '\n    void construct(const Pool& belief,Hist history) {\n        refresh=Refresh{};')
    code=replace(code,"        carried=next.size();", """        const char* mode=std::getenv("FOW_THREAT_REFRESH");
        if(observe_refresh && mode && (*mode=='1' || *mode=='2')){
            challenge(belief,history,next,represented,in_actual,picked);
            if(*mode=='2' && refresh.added){picked.clear();refresh.added=0;}
        }
        carried=next.size();""")
    code=replace(code,'        m.set("recallEntries",', '''        m.set("refreshAdded",refresh.added);m.flag("refreshTrigger",refresh.triggered);
        m.flag("refreshTimeout",refresh.timed_out);m.set("refreshSample",refresh.sampled);
        m.set("refreshSeconds",refresh.seconds);m.set("refreshGap",refresh.discrepancy);
        m.text("refreshExposed",refresh.exposed);m.text("refreshSafer",refresh.safer);
        m.set("recallEntries",''')
    code=replace(code,"    struct Refresh {","    bool observe_refresh=true;\n    struct Refresh {")
    search.write_text(code)
    path=dest/"brain.cpp"
    code=replace(path.read_text(),"bool empty=false;","bool empty=false;size_t solved=0;")
    code=replace(code,"            size_t seq,count;",'''            if(line.rfind("LABSUPPORT ",0)==0 && std::getenv("FOW_SUPPORT_AUDIT")){
                size_t requested=std::stoull(line.substr(11));
                if(!bot || !solved || solved!=requested)throw std::logic_error("unavailable private endpoint");
                std::cout<<bot->search->audit_private(bot->belief,bot->history).json()<<std::endl;
                continue;
            }
            solved=0;
            size_t seq,count;''')
    code=replace(code,"choice=uci(result.first);m=std::move(result.second);",
                 "choice=uci(result.first);m=std::move(result.second);solved=seq;")
    code=replace(code,"                auto started=now();", """                if(const char* list=std::getenv("FOW_REFRESH_TURNS")){
                    std::istringstream roster(list);size_t t;bool selected=false;
                    while(roster>>t)if(t==seq)selected=true;
                    bot->search->observe_refresh=selected;
                }
                auto started=now();""")
    path.write_text(code)
    exe=out/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",path,"-o",exe],check=True)
    contract=out/"contract.cpp"
    contract.write_text('#include "belief.cpp"\n#include "adaptive.hpp"\nusing namespace obscuro;\n' +
                        (HERE/"contract.inc").read_text()+'\nint main(){refresh_contract();}\n')
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",dest,contract,"-o",out/"contract"],check=True)
    check=subprocess.run([out/"contract"],check=True,capture_output=True,text=True)
    (out/"contract.txt").write_text(check.stdout)
    return exe
