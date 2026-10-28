#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
void require(bool condition,const char* message){if(!condition)throw std::runtime_error(message);}

void coverage_case(bool enabled) {
    Pool pool(true,1000);auto initial=pool.states[0];auto after=::apply(initial,parse_move("e2e4"));
    pool.states={::apply(after,parse_move("a7a6")),::apply(after,parse_move("h7h6")),::apply(after,parse_move("b7b6"))};
    Recall recall;RNG rng(17);std::vector<std::unique_ptr<Evaluator>> eval;
    eval.push_back(std::make_unique<Evaluator>("",true));Search search(true,recall,eval,rng,3);
    search.repair_small_support=enabled;
    Hist own=recall.append(0,"own");std::vector<NodePtr> old;
    for(int i=0;i<3;i++){
        std::array<Hist,2> histories{recall.append(0,"opp"+std::to_string(i)),own};
        auto node=search.leaf(pool.states[0],histories);old.push_back(node);
        Group group;group.roots.emplace_back(node);group.chance={1};group.reach=1./3;search.groups.push_back(group);
    }
    search.construct(pool,own);
    std::unordered_set<State,Hash> represented;
    for(auto& root:search.roots)if(root.node->histories[true]==own)represented.insert(root.node->board);
    require(search.carried==3,"Repair must retain every carried root");
    require(search.fresh_roots==(enabled?2:0),"Fresh-root deficit incorrect");
    require(represented.size()==(enabled?3:1),"Distinct support not repaired");
    for(auto& node:old)require(std::any_of(search.roots.begin(),search.roots.end(),[&](auto& r){return r.node==node;}),"Carried continuation pointer discarded");
}

int main(){
    initialize();try{
        coverage_case(false);coverage_case(true);
        Options options;options.adaptive=true;options.repair_small_support=true;options.nonterminal_shrink=true;
        Agent agent(true,options,true);
        require(agent.search->repair_small_support&&agent.search->nonterminal_shrink,"Agent flags not propagated");
        agent.reset_search();
        require(agent.search->repair_small_support&&agent.search->nonterminal_shrink,"Flags lost after recovery/reset");
        std::cout<<"Coverage and option integration passed\n";
    }catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
}
