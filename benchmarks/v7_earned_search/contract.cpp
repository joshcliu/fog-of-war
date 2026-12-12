#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

int main() {
    EarnedLedger l("gated");
    l.observe(999999,200000,false,1.);
    l.observe(10000000,2000000,false,.1);
    l.observe(10000000,2000000,false,4.);
    assert(l.balance==0.);
    l.observe(10000000,2000000,false,2.);
    assert(l.balance==.5 && l.allowance(19.)==0. && l.allowance(42.)==.5);
    l.charge(.55);
    assert(l.balance<0. && l.allowance(180.)==0.);
    l.observe(10000000,100,false,.5);
    assert(std::abs(l.balance-.075)<1e-12 && l.allowance(180.)==0.);
    l.observe(10000000,100,true,1.);
    assert(std::abs(l.balance-.325)<1e-12);
    EarnedLedger off(nullptr);off.observe(10000000,2000000,false,2.);assert(off.balance==0.);
    Recall recall;
    RNG rng(9121);
    std::vector<std::unique_ptr<Evaluator>> engines;
    Search search(true,recall,engines,rng);
    search.actual=std::make_shared<Info>(Identity{true,1},std::vector<Move>{parse_move("b1a3"),parse_move("b1c3")});
    Group g;
    g.reach=1.;
    for(int i=0;i<2;++i){
        auto n=std::make_shared<Node>();
        n->info=search.actual;
        for(const double v:Vec{1.,0.}){
            n->children.emplace_back(std::make_shared<Node>());
            n->children.back()->value=v;
        }
        g.roots.emplace_back(n);g.chance.push_back(.5);
    }
    search.groups.push_back(g);
    auto test=[&]{
        Search::EarnedWork w;
        std::vector<NodePtr> tasks;
        const bool reversed=search.compare_panels(0,1,rng,infinity,w,tasks);
        assert(w.measured);
        if(reversed)assert(tasks.size()==2 && w.means[0]*w.means[1]<0.);
        return reversed;
    };
    for(int i=0;i<64;++i)assert(!test());
    g.roots[0].node->children[0]->value=-1.;
    int hits=0;
    for(int i=0;i<64;++i)hits+=test();
    assert(hits>0 && hits<64);
    std::cout<<"ledger, independent panels, agreement and reversal passed\n";
}
