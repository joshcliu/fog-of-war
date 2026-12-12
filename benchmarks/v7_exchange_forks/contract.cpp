#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

int main() {
    initialize();
    Options opt;
    Agent agent(true,opt,true);
    Search& search=*agent.search;
    State state=from_fen("2r3k1/p3qQ1p/P3p1p1/2pbP3/1r1p4/1P1B4/2P3P1/4RRK1 b - - 1 33");
    auto node=search.leaf(state,{0,0});
    const int square=parse_move("f2f7").to;
    Search::ExchangeStats stats;
    auto& evaluator=*agent.evaluators.front();
    assert(!search.follow_exchange(node,square,0,evaluator,now()-1,stats));
    assert(node->children.empty());
    assert(search.follow_exchange(node,square,0,evaluator,infinity,stats));
    for(const std::string move:{"e7f7","f1f7","g8f7"}){
        assert(node->children.size()==actions(node->board).size());
        size_t j=0;
        while(j<node->children.size() && uci(node->info->actions[j])!=move)++j;
        assert(j<node->children.size());
        node=node->children[j];
    }
    assert(node->board.kind(square)==5 && stats.max_captures>=3);
    std::cout<<"Qxf7 Rxf7 Kxf7 verified, all legal alternatives retained; expired budget stopped before expansion\n";
}

