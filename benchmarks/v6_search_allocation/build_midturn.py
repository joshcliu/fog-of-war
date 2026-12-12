"""Build a research-only native worker with an in-turn branch point."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent


def build(base,out):
    src=out/"sources"
    shutil.copytree(base,src)
    shutil.copyfile(HERE/"midturn.hpp",src/"midturn.hpp")
    brain=src/"brain.cpp"
    body=replace(brain.read_text(),'#include "adaptive.hpp"', '#include "midturn.hpp"\n#include "adaptive.hpp"')
    body=replace(body,"            size_t seq,count;",'''            if(line=="LABMID" && bot && role=="candidate"){
                allocation_lab::armed=true;std::cout<<"{\\"armed\\":true}"<<std::endl;continue;
            }
            size_t seq,count;''')
    body=replace(body,'m.set("seq",seq);','allocation_lab::armed=false;m.set("seq",seq);')
    brain.write_text(body)
    header=src/"search.hpp"
    body=replace(header.read_text(),"    void expand_once(",'''    // Only the lab path populates this turn-local target pool. Worker access is under mutex.
    std::vector<NodePtr> target_roots;
    std::discrete_distribution<size_t> target_draw;
    RNG target_rng;
    size_t target_index=0;
    uint64_t target_started=0,target_finished=0;
    double target_until=0.;
    NodePtr directed_leaf(bool exploring){
        auto root=target_roots[target_draw(target_rng)];
        if(root->fresh)return {};
        std::vector<std::pair<Info*,size_t>> path{{root->info.get(),target_index}};
        auto node=root->children.at(target_index);
        while(!node->children.empty()){
            if(node->fresh)return {};
            auto& info=*node->info;
            auto dist=info.player==exploring?info.exploration():info.rm.strategy;
            size_t a=draw(dist,target_rng);path.emplace_back(&info,a);node=node->children[a];
        }
        if(node->terminal || node->expanding)return {};
        for(auto [info,a]:path)info->visit(a);
        return node;
    }
    void expand_once(''')
    body=replace(body,"NodePtr node;bool biased=false;","NodePtr node;bool biased=false,directed=false;")
    body=replace(body,"            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);",
        """            if(!target_roots.empty() && now()<target_until){
                ++target_started;node=directed_leaf(exploring);directed=bool(node);
            }
            if(!directed){
            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);""")
    body=replace(body,"            if(node->terminal||node->expanding)return;",
                      "            }\n            if(node->terminal||node->expanding)return;")
    body=replace(body,"        if(expand(node,evaluator)&&biased){",'''        bool added=expand(node,evaluator);
        if(added && directed){std::lock_guard<std::mutex> guard(mutex);++target_finished;}
        if(added && biased){''')
    resume=(HERE/"resume.inc").read_text()
    resume=replace(resume,"target_index=allocation_mode", "auto separate=rng;target_rng.seed(separate()^0x49aa9253ULL);\n                target_index=allocation_mode")
    body=replace(body,"    // Only the lab path populates",(HERE/"tree_digest.inc").read_text()+"    // Only the lab path populates")
    body=replace(body,"        try{\n            if(parallel&&!rounds){",resume+"        try{\n            if(parallel&&!rounds){")
    body=replace(body,"for(int i=0;i<(rounds?10:100000);i++)","for(int i=0;i<(rounds || allocation_mode==\"fixed-tail\"?10:100000);i++)")
    body=replace(body,"if(!rounds&&now()>=settle_end)break;",'if(!rounds&&allocation_mode!="fixed-tail"&&now()>=settle_end)break;')
    body=replace(body,'m.set("recallEntries",recall.links.size());','''m.set("recallEntries",recall.links.size());
        if(midturn){
            m.set("prefixIterations",prefix_rounds);m.set("prefixLoopSeconds",prefix_elapsed);
            m.set("remainingLoopAtFork",resume_left);m.set("requestedSliceAvailable",slice_seconds);
            m.text("allocationDigest",lab_tree_digest());m.text("allocationMode",allocation_mode);m.text("targetMove",target_move);
            m.set("targetAttempts",directed_attempts);m.set("targetCompleted",directed_completed);
        }''')
    header.write_text(body)
    subprocess.run(["c++","-std=c++17","-pthread","-O3",src/"brain.cpp","-o",out/"brain"],check=True)
