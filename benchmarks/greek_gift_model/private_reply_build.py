"""Install a private-view expansion proposal in a study copy of frozen v7."""
import json
import math
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def build(p,out):
    src=out/"sources";shutil.copytree(ROOT/p["frozenExperiment"]/"sources",src)
    odds=json.loads((ROOT/p["odds"]).read_bytes())
    head=json.loads((ROOT/p["head"]).read_bytes())
    assert head["alphabet"]=="PNBRQKpnbrqk?-#" and len(head["weights"])==1620 and len(odds)==4096
    model=(ROOT/"benchmarks/contextual_search/history.cpp").read_text()
    start=model.index("constexpr const char* alphabet")
    end=model.index("\nbool live(",start)
    params=""
    for name,values in (("reply_logits",[math.log(v) for v in odds]),("reply_context",head["weights"])):
        assert all(map(math.isfinite,values))
        params+="static constexpr double "+name+"[]={"+",".join(map(repr,values))+"};\n"
    (src/"private_reply.hpp").write_text("namespace private_reply {\n"+params+model[start:end]+
            (HERE/"private_reply_order.hpp").read_text()+"\n}\n")
    search=src/"search.hpp"
    s=replace(search.read_text(),"struct PRM {",'#include "private_reply.hpp"\nstruct PRM {')
    s=replace(s,"    uint64_t visits=0;","    Vec forecast_four;\n    uint64_t visits=0;")
    s=replace(s,"    bool king_sampling=false;","""    const private_reply::ReplyOrder reply_order=private_reply::reply_order_mode();
    uint64_t opponent_walks=0, forecast_draws=0, forecast_additions=0;
    bool king_sampling=false;""")
    s=replace(s,"NodePtr node;bool biased=false;","NodePtr node;bool biased=false, used_forecast=false;")
    s=replace(s,"            if(priority)threat_attempts++;","""            bool guide=reply_order!=private_reply::ReplyOrder::native && exploring!=me && (++opponent_walks%2==0);
            if(priority)threat_attempts++;""")
    marker="                size_t action=draw(distribution,random);"
    s=replace(s,marker,"""                if(guide && info.player!=me){
                    guide=false;
                    const int turn=ply(node->board)/2+1;
                    if(turn>=5 && turn<=24 && info.actions.size()>=5){
                        if(info.forecast_four.empty()){
                            auto view=observation(node->board,info.player);
                            auto probs=private_reply::private_reply_scores(reply_order,view,info.player,info.actions);
                            info.forecast_four=private_reply::four_replies(probs,info.actions);
                        }
                        distribution=info.forecast_four;
                        used_forecast=true;
                        ++forecast_draws;
                    }
                }
"""+marker)
    s=replace(s,"        if(expand(node,evaluator)&&biased){","""        const bool added=expand(node,evaluator);
        if(added && used_forecast){
            std::lock_guard<std::mutex> guard(mutex);++forecast_additions;
        }
        if(added && biased){""")
    s=replace(s,"        construct(belief,history);","        opponent_walks=forecast_draws=forecast_additions=0;\n        construct(belief,history);")
    s=replace(s,'        Metrics m;m.text("implementation","cpp");','''        Metrics m;m.text("implementation","cpp");
        if(reply_order!=private_reply::ReplyOrder::native){
            m.set("guidedReplyDraws",forecast_draws);
            m.set("guidedReplyExpansions",forecast_additions);
        }''')
    search.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    # Exercise the exact compiled scorer against a separately implemented private oracle.
    source=(src/"brain.cpp").read_text().split("int main(",1)[0]+r"""
int main(){
    std::string line;
    while(std::getline(std::cin,line)){
        std::istringstream stream(line);
        char side; std::string view,uci_move;
        stream>>side>>view;
        std::vector<Move> moves;
        while(stream>>uci_move)moves.push_back(parse_move(uci_move));
        for(auto mode:{private_reply::ReplyOrder::captures,private_reply::ReplyOrder::learned}){
            auto raw=private_reply::private_reply_scores(mode,view,side=='w',moves);
            std::cout<<array_json(raw)<<std::endl<<array_json(private_reply::four_replies(raw,moves))<<std::endl;
        }
    }
}
"""
    (src/"reply_probe.cpp").write_text(source)
    subprocess.run(["c++","-O2","-std=c++17","-pthread",src/"reply_probe.cpp","-o",out/"reply_probe"],check=True)
