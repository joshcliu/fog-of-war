#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
#include <iostream>
using namespace obscuro;

int main() {
    initialize();
    Options options;
    options.paper_v2 = options.deep_reserve = true;
    options.worlds = 1;
    options.rounds = 4;
    options.parallel = false;
    Agent agent(true, options, true);
    agent.observe(observation(agent.belief.states.at(0),true));
    agent.choose(180.);
    auto& search = *agent.search;
    const auto gen = search.generation;
    const int target = ply(agent.belief.states.front());
    const auto history = agent.history;
    std::map<Info*,std::pair<Vec,Vec>> original;
    for (const auto& i : search.infos) original.emplace(i.second.get(),std::make_pair(i.second->cf_values,i.second->utilities));
    std::vector<std::pair<Node*,bool>> fresh;
    std::function<void(const NodePtr&)> visit = [&](const NodePtr& node){
        fresh.emplace_back(node.get(), node->fresh);
        for(const auto& child:node->children) visit(child);
    };
    for(const auto& r:search.roots) visit(r.node);
    auto unchanged = [&](){
        for(const auto& [i,v]:original) assert(i->cf_values==v.first && i->utilities==v.second);
        for(const auto& [n,f]:fresh) assert(n->fresh==f);
        assert(gen==search.generation);
    };
    bool interrupted=false;
    try { search.prepare(gen,history,target,now()-1.); }
    catch (const Deadline&) { interrupted=true; }
    assert(interrupted);
    unchanged();
    auto draft=search.prepare(gen,history,target,infinity);
    assert(draft.covered && !draft.groups.empty() && !draft.writes.changed.empty());
    assert(draft.matches(gen,history,target));
    assert(!draft.matches(gen+1,history,target));
    assert(!draft.matches(gen,history+1,target));
    assert(!draft.matches(gen,history,target+1));
    unchanged();
    { auto discarded=std::move(draft); }
    unchanged();
    std::cout<<"Discarded harvest and deadline preserve live fields. Generation, history and ply checked.\n";
}

