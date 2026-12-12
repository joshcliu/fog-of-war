#include "belief.cpp"
#include "search.hpp"
using namespace obscuro;
int main(){
    initialize();
    auto a=std::make_shared<Node>(), b=std::make_shared<Node>(), c=std::make_shared<Node>(), off=std::make_shared<Node>();
    auto current=std::make_shared<Info>(Identity{true,1},std::vector<Move>{{0,1}});
    a->info=b->info=c->info=current;
    a->histories[true]=b->histories[true]=c->histories[true]=1;
    a->board=b->board=from_fen("3k4/8/8/8/8/8/8/K3R3 w - - 0 1");
    c->board=from_fen("2k5/8/8/8/8/8/8/K3R3 w - - 0 1");
    std::vector<Group> groups(2);
    groups[0].roots={Root(a),Root(off)};groups[1].roots={Root(b),Root(c)};
    Search::CurrentBoardMass scheme;scheme.prepare(groups,true,1,infinity);
    if(scheme.distinct!=2 || scheme.slots.size()!=3)return 1;
    WeightedRoots original={{a,.4},{off,.8},{b,0},{c,0}},changed=original;
    scheme.apply(changed);
    Vec expected{.325,.8,.025,.05};
    for(size_t i=0;i<4;++i) if(std::abs(changed[i].second-expected[i])>1e-12)return 2;
    WeightedRoots zero={{a,0},{off,.8},{b,0},{c,0}},copy=zero;
    scheme.apply(copy);
    if(copy!=zero)return 3;
    std::cout<<"Distinct board mass, duplicate histories, off-path mass and zero current reach passed\n";
}
