#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

static void check_response(bool self) {
    auto opponent=std::make_shared<Info>(Identity{!self,2},std::vector<Move>(2));
    opponent->rm=PRM(2,0);
    auto ours=std::make_shared<Info>(Identity{self,1},std::vector<Move>(2));
    auto node=[](double score){auto n=std::make_shared<Node>();n->value=score;return n;};
    auto risky=node(0);
    risky->info=opponent;
    risky->children={node(-.1),node(1.)};
    auto root=node(0);
    root->info=ours;
    root->children={node(.05),risky};
    WeightedRoots roots{{root,1.}};
    cfr_pass(roots,self,self);
    assert(ours->utilities[0]>ours->utilities[1]);
    opponent->model_reply={0.,1.};
    opponent->model_share=.2;
    opponent->refresh_reply();
    assert(std::abs(value(risky)-.12)<1e-12);
    cfr_pass(roots,self,self);
    assert(ours->utilities[1]>ours->utilities[0]);
    // Positive-regret matching starts with no accumulated regret. When the
    // seeded pure strategy is already optimal, its first update has zero
    // positive regrets and uses the existing uniform fallback.
    ours->rm=PRM(2,1);
    cfr_pass(roots,!self,self);
    assert(std::abs(opponent->rm.strategy[1]-.5)<1e-12);
    assert(std::abs(opponent->played()[1]-.6)<1e-12);
    cfr_pass(roots,!self,self);
    assert(opponent->rm.strategy[0]>.99 && std::abs(opponent->played()[1]-.2)<1e-12);
}
int main(int argc,char** argv) {
    assert(argc==2);initialize();policy::Table table;assert(table.load(argv[1]));
    for(bool self:{true,false}){
        check_response(self);
        State a=from_fen(self?"7k/8/8/8/8/8/8/K7 w - - 0 20":"7k/8/8/8/8/8/8/K7 b - - 0 20");
        State b=a;b.put(self?48:8,3,!self,false);
        assert(observation(a,self)==observation(b,self));
        auto check=[&](const State& world){
            Info info({self,1},actions(world));
            info.set_reply(observation(world,self),20,table,.2);
            assert(std::abs(std::accumulate(info.played().begin(),info.played().end(),0.)-1.)<1e-12);
            return info.model_reply;
        };
        assert(check(a)==check(b));
    }
}
