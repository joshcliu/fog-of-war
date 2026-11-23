#include "belief.cpp"
#include "adaptive.hpp"

using namespace obscuro;
int main(){
    initialize();
    Recall recall;
    std::vector<std::unique_ptr<Evaluator>> eval;
    RNG rng(137);
    Search s(true,recall,eval,rng);
    constexpr Hist own=9;
    auto root=[&](int square, Hist history, double alt){
        Root r(std::make_shared<Node>());
        r.node->histories[1]=history;
        r.node->board.pieces[1]=r.node->board.colors[0]=bit(square);
        r.alternate=alt;
        return r;
    };
    // Two c6 paths in different opponent groups and a third off-history
    // c6 path. The latter must preserve its absolute joint probability.
    Group a,b;
    a.roots={root(42,own,-.5),root(17,own,.8),root(42,7,-.2)};
    a.chance={.3,.5,.2}; a.prior=.5; a.alt=.21;
    b.roots={root(42,own,.2),root(17,own,-.4)}; b.chance={.6,.4};b.prior=.5;b.alt=-.04;
    s.groups={a,b};
    s.selector=std::make_shared<Info>(Identity{false,1},std::vector<Move>(2));
    auto scores=[](const std::vector<Placement>& keys,double){
        Vec result;
        for(auto& key:keys) result.push_back(std::log(key[1]==bit(42)?9.:1.));
        return result;
    };
    auto check=[](bool condition){if(!condition) throw std::runtime_error("placement mass contract");};
    auto near=[&](double x,double y){check(std::abs(x-y)<1e-10);};
    s.weight_placements(own,now()+3,scores);
    auto joint=[&](size_t g,size_t i){return s.groups[g].prior*s.groups[g].chance[i];};
    // Original supported knight mass .45 -> (.45 + .9*.9)/2 = .63.
    near(joint(0,0)+joint(1,0),.63);near(joint(0,0)/joint(1,0),.5);
    near(joint(0,2),.1);near(s.groups[0].prior+s.groups[1].prior,1.);
    near(s.groups[0].alt,(-.5*joint(0,0)+.8*joint(0,1)-.2*joint(0,2))/s.groups[0].prior);
    s.restore_chance();
    near(joint(0,0),.15);near(joint(0,2),.1);near(joint(1,1),.20);
    near(s.groups[1].alt,b.alt);
    auto expire=[](const auto&,double)->Vec{throw PriorTimeout{};};
    bool caught=false;
    try{s.weight_placements(own,now()+3,expire);}catch(const PriorTimeout&){caught=true;}
    check(caught&&s.structural.empty());near(joint(0,0),.15);
    std::cout<<"{\"mass\":true,\"offHistory\":true,\"duplicate\":true,\"restored\":true,\"expiry\":true}\n";
}
