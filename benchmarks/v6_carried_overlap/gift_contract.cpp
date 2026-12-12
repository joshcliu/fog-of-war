#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
#include <iostream>
#include <set>
using namespace obscuro;

int main(){
    initialize();
    Options opt; opt.paper_v2=opt.deep_reserve=true;opt.worlds=1;opt.rounds=40;opt.parallel=false;
    Agent agent(true,opt,true);
    agent.observe(observation(agent.belief.states.front(),true));agent.choose(180.);
    auto& tree=*agent.search;
    std::set<Hist> targets;
    std::function<void(const NodePtr&)> visit=[&](const NodePtr& n){
        if(ply(n->board)==2 && !n->terminal){targets.insert(n->histories[tree.me]);return;}
        for(auto& c:n->children)visit(c);
    };
    for(auto& r:tree.roots)visit(r.node);
    assert(!targets.empty());
    size_t verified=0;
    for(Hist history:targets){
        for(auto& [key,info]:tree.infos)if(info->player!=tree.me)
            for(size_t i=0;i<info->cf_values.size();i++)info->cf_values[i]=-10000.-i;
        auto draft=tree.prepare(tree.generation,history,2,infinity);
        auto expected=tree.harvest(2,history,infinity);
        assert(expected.size()==draft.roots.size());
        for(size_t i=0;i<expected.size();i++){
            const auto& a=expected[i];const auto& b=draft.roots[i];
            assert(a.node==b.node && a.gift==b.gift && a.alternate==b.alternate);
            assert(a.counter_reach==b.counter_reach && a.opponent_reach==b.opponent_reach);
            verified++;
        }
    }
    assert(verified>0);
    std::cout<<verified<<" path gifts and alternatives matched despite deliberately stale opponent values.\n";
}

