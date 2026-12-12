"""Build two opt-in changes from the archived submitted v6 sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).parent

def build(base, out):
    dest = out / "sources"
    shutil.copytree(base, dest)
    runtime = dest / "runtime.hpp"
    src = runtime.read_text()
    src = replace(src, "analyse(State state,int multipv,double deadline)", "analyse(State state,int multipv,double deadline,int depth=1)")
    src = replace(src, 'send("go depth 1")', 'send("go depth "+std::to_string(depth))')
    src = replace(src, "std::string token,move;", "std::string token,move;int reported_depth=0;")
    src = replace(src, 'if(token=="score"){','if(token=="depth"){in>>reported_depth;}else if(token=="score"){')
    src = replace(src, "if(score&&!move.empty())", "if(score&&!move.empty()&&(depth==1||reported_depth==depth))")
    src = replace(src, "children_,double deadline=infinity)", "children_,double deadline=infinity,int depth=1)")
    src = replace(src, "auto key=to_fen(board);", 'auto key=to_fen(board);if(depth!=1)key=std::to_string(depth)+"|"+key;')
    src = replace(src, "analyse(board,256,deadline)", "analyse(board,256,deadline,depth)")
    src = replace(src, "analyse(children_[i],1,deadline)", "analyse(children_[i],1,deadline,depth)")
    runtime.write_text(src)

    path = dest / "search.hpp"
    src = replace(path.read_text(), "class Search {", (HERE/"issue.hpp").read_text()+"\nclass Search {")
    src = replace(src, "    void construct(const Pool& belief,Hist history) {", (HERE/"rescore.inc").read_text()+"\n    void construct(const Pool& belief,Hist history) {")
    src = replace(src, 'construct(belief,history);phase="solve";', '''
        const char* flag=std::getenv("FOW_MISTY_ISSUE");
        bool watch=flag && std::string(flag)=="stable" && !rounds;
        bool deepen=flag && std::string(flag)=="recapture";
        PolicyCheckpoints gauge;bool stopped_early=false;double released=0.;
        construct(belief,history);
        Rescore scored;
        if(deepen)scored=rescore(belief,history);
        phase="solve";''')
    src = replace(src, "completed++;record_support();", """completed++;record_support();
                    if(watch && gauge.ready(actual->rm.strategy,completed,(now()-constructed)/seconds)){
                        stopped_early=true;released=std::max(0.,loop_end-now());break;
                    }""")
    src = replace(src, 'm.set("constructionSeconds",', '''m.flag("stabilityStop",stopped_early);m.set("refinementLeft",released);
        m.set("policyChecks",gauge.checkpoints);m.set("largestRootMovement",gauge.largest_change);
        m.flag("recaptureEligible",scored.eligible);m.flag("recaptureUpdated",scored.applied);
        m.flag("recaptureTimeout",scored.timeout);m.set("recaptureBoards",scored.boards);
        m.set("recaptureLeaves",scored.leaves);m.set("recaptureChanges",scored.changed);
        m.set("recaptureSeconds",scored.seconds);
        m.set("constructionSeconds",''')
    path.write_text(src)

    brain = dest / "brain.cpp"
    src = replace(brain.read_text(), "auto started=now();", """auto started=now();
                U before=bot->belief.states.empty()?0:own_nonpawns(bot->belief.states.front(),side);""")
    src = replace(src, "auto result=bot->search->solve", """bot->search->lost_piece=before & ~own_nonpawns(bot->belief.states.front(),side);
                        auto result=bot->search->solve""")
    brain.write_text(src)
    exe = out / "brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",brain,"-o",exe],check=True)
    contract = out / "issue-contract"
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",dest,HERE/"contract.cpp","-o",contract],check=True)
    return exe, contract
