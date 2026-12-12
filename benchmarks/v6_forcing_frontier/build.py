"""Build the opt-in forced-king extension from the frozen submission source."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).parent

def build(base, out):
    src=out/"sources"
    shutil.copytree(base,src)
    search=src/"search.hpp"
    code=replace(search.read_text(),"class Search {",(HERE/"proof.hpp").read_text()+"\nclass Search {")
    start="    void construct(const Pool& belief,Hist history) {"
    code=replace(code,start,(HERE/"extension.inc").read_text()+(HERE/"audit.inc").read_text()+start)
    needle="            std::lock_guard<std::mutex> guard(mutex);\n            Identity id{"
    code=replace(code,needle,'''            size_t found=0,changed=0;
            if(proof_mode){
                for(auto& child:children){
                    if(child->terminal || !forced_king_loss(child->board))continue;
                    const double exact=child->board.turn==me?-1.:1.;
                    ++found;changed+=std::abs(child->value-exact)>.01;
                    child->value=exact;
                }
            }
            std::lock_guard<std::mutex> guard(mutex);
            proofs+=found;corrected_proofs+=changed;
            Identity id{''')
    code=replace(code,'        construct(belief,history);phase="solve";','''        const char* flag=std::getenv("FOW_FORCING_FRONTIER");
        proof_mode=flag && std::string(flag)=="frontier"?2:flag && std::string(flag)=="leaf"?1:0;
        proofs=corrected_proofs=scanned_roots=targeted_expansions=0;
        construct(belief,history);phase="solve";''')
    code=replace(code,"        auto join=[&](){",'''        std::vector<NodePtr> frontier_roots;
        if(proof_mode==2 && parallel && !rounds)select_frontier_roots(history,frontier_roots);
        auto join=[&](){''')
    code=replace(code,"                        RNG random(seed);bool exploring=me;","""                        RNG random(seed);bool exploring=me;size_t visits=0,cursor=0;""")
    code=replace(code,"                            if(paper_v2){","""                            if(worker==0 && cursor<frontier_roots.size() && visits++%4==0 && now()<constructed+.2*seconds)
                                probe_frontier(frontier_roots[cursor++],*engine);
                            if(paper_v2){""")
    code=replace(code,'        m.set("constructionSeconds",','''        m.set("verifiedLeaves",proofs);m.set("correctedLeaves",corrected_proofs);
        m.set("frontierScans",scanned_roots);m.set("frontierExpanded",targeted_expansions);
        m.set("constructionSeconds",''')
    search.write_text(code)
    brain=src/"brain.cpp"
    code=replace(brain.read_text(),"bool empty=false;","bool empty=false;size_t last=0;")
    code=replace(code,"            size_t seq,count;",'''            if(line.rfind("PROOF ",0)==0 && std::getenv("FOW_PROOF_AUDIT")){
                std::istringstream request(line.substr(6));size_t t;std::string action,reply;
                if(!(request>>t>>action>>reply) || !bot || !last || t!=last)throw std::runtime_error("audit outside solved endpoint");
                std::cout<<bot->search->proof_audit(bot->belief,bot->history,parse_move(action),parse_move(reply)).json()<<std::endl;
                continue;
            }
            last=0;
            size_t seq,count;''')
    code=replace(code,"choice=uci(result.first);m=std::move(result.second);","choice=uci(result.first);m=std::move(result.second);last=seq;")
    brain.write_text(code)
    exe=out/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",brain,"-o",exe],check=True)
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",src,HERE/"contract.cpp","-o",out/"contract"],check=True)
    return exe
