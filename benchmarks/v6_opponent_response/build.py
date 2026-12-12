"""Build the private-response variant from the archived, immutable v6 sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent

def build(base, out, weights):
    if len(weights)!=28:
        raise ValueError("Expected all 28 private features")
    src=out/"sources"
    shutil.copytree(base,src)
    (src/"response_weights.hpp").write_text("constexpr double reply_weights[]={"+",".join(map(repr,weights))+"};\n")
    shutil.copyfile(HERE/"response.inc",src/"response.inc")
    header=src/"search.hpp"
    text=header.read_text()
    text=replace(text,"using Identity=", '#include "response.inc"\nusing Identity=')
    text=replace(text,"    Vec utilities,cf_values", "    int predicted=-1;\n    Vec free_policy;\n    Vec utilities,cf_values")
    text=replace(text,"    State board;","    State board;\n    std::array<int,2> last_target{{-1,-1}};")
    text=replace(text,"bool update=true,double deadline=infinity) {",
                 "bool update=true,double deadline=infinity,ResponseCounts* counts=nullptr) {")
    text=replace(text,"if(update)info.rm.observe(entry.utility);", """if(update)observe_reply(info.rm,info.free_policy,info.predicted,
                                entry.utility,info.utilities,entry.mass,counts);""")
    text=replace(text,"    bool threat_search=false;",'''    bool threat_search=false;
    const bool private_response=std::getenv("FOW_PRIVATE_RESPONSE") &&
        std::string(std::getenv("FOW_PRIVATE_RESPONSE"))=="1";
    ResponseCounts response_counts;''')
    text=replace(text,"children.push_back(leaf(board,histories,node->trail));boards.push_back(board);",
                 """children.push_back(leaf(board,histories,node->trail));boards.push_back(board);
                    if(private_response){
                        children.back()->last_target=node->last_target;
                        children.back()->last_target[node->board.turn]=move.to;
                    }""")
    text=replace(text,"                entry=infos.emplace(id,std::move(info)).first;",'''                if(private_response && id.first!=me && list.size()>1){
                    const bool actor=id.first;
                    std::string seen=observation(node->board,actor);
                    bool king_capture=std::any_of(list.begin(),list.end(),[&](Move m){
                        return std::tolower(seen[m.to])=='k';
                    });
                    if(!king_capture){
                        const auto& parent=node->trail->previous;
                        std::string before=parent?observation(parent->position,actor):seen;
                        Vec q=reply_probabilities(seen,before,node->last_target[actor],actor,list);
                        size_t modal=0;
                        for(size_t i=1;i<q.size();++i)
                            if(q[i]>q[modal] || (q[i]==q[modal] && uci(list[i])<uci(list[modal])))modal=i;
                        if(q[modal]>=.45){info->predicted=int(modal);++response_counts.confident;}
                    }
                }
                entry=infos.emplace(id,std::move(info)).first;''')
    text=replace(text,"cfr_pass(weighted_roots(false),!me,me,true,hard_deadline);",
                 "cfr_pass(weighted_roots(false),!me,me,true,hard_deadline,&response_counts);")
    text=replace(text,"hard_deadline=deadline;double start", "response_counts={};hard_deadline=deadline;double start")
    text=replace(text,'        m.set("positions",belief.states.size());','''        if(private_response){
            m.set("responseNewConfident",response_counts.confident);
            m.set("responseEligibleUpdates",response_counts.updates);
            m.set("responseMovedUpdates",response_counts.moved);
            m.set("responseRejectedUpdates",response_counts.rejected);
        }
        m.set("positions",belief.states.size());''')
    header.write_text(text)
    for source,target in ((src/"brain.cpp",out/"brain"),(HERE/"check.cpp",out/"check")):
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",str(src),str(source),"-o",str(target)],check=True)
    return out/"brain"
