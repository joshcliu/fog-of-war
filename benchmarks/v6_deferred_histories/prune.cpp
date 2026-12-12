#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>

int main() {
    using namespace obscuro;
    initialize();
    for (auto [fen,action] : std::vector<std::pair<std::string,std::string>>{
            {"r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1","e1g1"},
            {"4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 13","e5d6"},
            {"4k3/8/8/8/8/8/6p1/4K3 b - - 0 23","g2g1n"}}) {
        auto parent=from_fen(fen);
        auto menu=actions(parent);
        auto action_it=std::find_if(menu.begin(),menu.end(),[&](Move m){return uci(m)==action;});
        if(action_it==menu.end()) return 1;
        Recall r;
        RNG rng(19);
        std::vector<std::unique_ptr<Evaluator>> engines;
        Search search(parent.turn,r,engines,rng,32);
        std::array<Hist,2> ids{};
        for(bool side:{false,true}) ids[side]=r.append(0,"o:"+observation(parent,side));
        auto dead=r.append(0,"unused");
        auto child=search.leaf(::apply(parent,*action_it),ids);
        child->deferred_move=*action_it;
        r.prune({child->histories[0],child->histories[1]});
        if(r.links.count({0,"unused"})||!dead) return 2;
        search.finish_history(child);
        auto expected=ids;
        expected[parent.turn]=r.links.at({expected[parent.turn],"a:"+action});
        for(bool s:{false,true}) expected[s]=r.links.at({expected[s],"o:"+observation(child->board,s)});
        search.finish_history(child);
        if(child->histories!=expected||search.edges_materialized!=1) return 3;
        r.prune({expected[0],expected[1]});
        for(bool s:{false,true}) if(r.links.at({0,"o:"+observation(parent,s)})!=ids[s]) return 4;
    }
    std::cout<<"3 checked special moves with both histories retained\n";
}
