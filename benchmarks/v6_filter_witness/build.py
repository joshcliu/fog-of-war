"""Instrument the acceptance branch of the submitted belief enumerator."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent


def instrument(src):
    path=src/"belief.cpp"
    code=replace(path.read_text(),"int fb_observe(void* p,const char* view,double seconds) {", """
struct WitnessProbe {
    Clock::time_point entered=Clock::now(), first{}, enumerated{};
    uint64_t candidate=0;
    State board{};
    void accept(const State& child,uint64_t index) {
        candidate=index;board=child;first=Clock::now();
    }
};
int fb_observe(void* p,const char* view,double seconds,WitnessProbe* probe=nullptr) {""")
    code=replace(code,"            if(sampling){sample.offer(child);return;}", """            if(probe && !probe->candidate)probe->accept(child,pool.generated);
            if(sampling){sample.offer(child);return;}""")
    code=replace(code,"        std::vector<State> committed;", """        if(probe)probe->enumerated=Clock::now();
        std::vector<State> committed;""")
    path.write_text(code)


def build(base,out):
    src=out/"sources";shutil.copytree(base,src)
    instrument(src)
    path=src/"brain.cpp"
    code=replace(path.read_text(),"bot=std::make_unique<Agent>(side,opt);","bot=std::make_unique<Agent>(side,opt,true);")
    code=replace(code,"                auto started=now();", """                auto started=now();
                WitnessProbe final_view;
                double first=-1, enumerated=-1, finished=-1, ready_at=-1, window=0, bank_window=0;
                uint64_t generated=0;bool entered=false, committed=false, overflowed=false;
                size_t input_boards=0;std::string phase="skipped";""")
    code=replace(code,"                        if(fb_observe(&bot->belief,v.c_str(),0.)){", """
                        const bool last=&v==&views.back();
                        if(last){
                            entered=true;input_boards=bot->belief.states.size();
                            phase=!bot->belief.started?"initial":bot->belief.pending?"afterOwn":"afterEnemy";
                            final_view.entered=Clock::now();
                        }
                        int rc=fb_observe(&bot->belief,v.c_str(),0.,last?&final_view:nullptr);
                        if(last){
                            auto returned=Clock::now();
                            auto since=[&](auto t){return std::chrono::duration<double>(t-final_view.entered).count();};
                            generated=bot->belief.generated;finished=since(returned);committed=rc==0;
                            overflowed=bot->belief.overflow_updates!=over;
                            if(final_view.enumerated!=Clock::time_point{})enumerated=since(final_view.enumerated);
                            if(final_view.candidate){
                                first=since(final_view.first);window=finished-first;
                                ready_at=std::chrono::duration<double>(final_view.first.time_since_epoch()).count();
                            }
                        }
                        if(rc){""")
    a=code.index("                if(!empty && now()<deadline){")
    z=code.index("                if(prefix){",a)
    code=code[:a]+"""                // The replay supplies all actual own moves. No solver or true-board inputs.
                if(final_view.candidate)bank_window=std::max(0.,std::min(window,deadline-ready_at));
                m.flag("entered",entered);m.flag("committed",committed);m.flag("overflowed",overflowed);
                m.text("phase",phase);m.set("beforeBoards",input_boards);m.set("candidate",final_view.candidate);
                m.set("generated",generated);m.set("firstS",first);m.set("enumeratedS",enumerated);
                m.set("endS",finished);m.set("remainingS",window);m.set("withinBankS",bank_window);
                m.set("bankAtWitness",ready_at<0?-1:deadline-ready_at);
                auto digest=[](const auto& states){uint64_t h=1;for(const auto& s:states)h=h*1099511628211ULL^Hash{}(s);return std::to_string(h);};
                m.text("activeDigest",digest(bot->belief.states));m.text("reserveDigest",digest(bot->spare->anchor.states));
"""+code[z:]
    path.write_text(code)
    exe=out/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",path,"-o",exe],check=True)
    fixture=out/"witness-contract"
    subprocess.run(["c++","-std=c++17","-O2","-I",src,HERE/"contract.cpp","-o",fixture],check=True)
    result=subprocess.run([fixture],check=True,capture_output=True,text=True)
    (out/"contract.txt").write_text(result.stdout)
    return exe

