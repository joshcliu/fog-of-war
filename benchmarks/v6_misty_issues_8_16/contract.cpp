#include <cassert>
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;

int main(int argc,char** argv){
    if(argc!=2)return 2;
    initialize();
    PolicyCheckpoints stable,drift,flip,late,too_few;
    Vec p{.90,.10},q{.89,.11},r{.895,.105};
    for(auto gauge:{&stable,&drift,&flip,&late,&too_few})assert(!gauge->ready(p,10,.51));
    assert(!stable.ready(q,15,.63));assert(stable.ready(r,21,.76));
    assert(!drift.ready(Vec{.82,.18},15,.63));assert(!drift.ready(p,25,.76));
    assert(!flip.ready(Vec{.1,.9},15,.63));assert(!flip.ready(p,25,.76));
    assert(!late.ready(q,22,.76));assert(!late.ready(r,30,.85));
    assert(!too_few.ready(q,11,.63));assert(!too_few.ready(q,16,.76));
    State b=from_fen("r2r2k1/pp3pbp/4B1p1/8/4p2P/1P2P3/P1Q2PP1/2K4R b - - 0 18");
    auto menu=actions(b); U target=bit(parse_move("f7e6").to);
    assert(can_recapture(target,b,menu));assert(!can_recapture(0,b,menu));
    assert(!can_recapture(target|bit(0),b,menu));
    std::vector<State> children;
    for(auto m:menu)children.push_back(::apply(b,m));
    Evaluator eval(argv[1]);Metrics result;
    auto shallow=eval.children(b,menu,children,infinity,1);
    auto deeper=eval.children(b,menu,children,infinity,4);
    assert(eval.children(b,menu,children,infinity,1)==shallow);
    assert(eval.children(b,menu,children,infinity,4)==deeper);
    assert(eval.cache.size()==2 && shallow!=deeper);
    for(auto name:{"f7e6","g8f8"}){
        size_t i=0;while(i<menu.size() && uci(menu[i])!=name)++i;
        assert(i<menu.size());
        Metrics scores;scores.set("depth1Black", -shallow[i]);scores.set("depth4Black",-deeper[i]);
        result.fields[name]=scores.json();
    }
    Pool pool(false,4000000);pool.states={b};
    Recall recall;RNG rng(2243701001);
    std::vector<std::unique_ptr<Evaluator>> engines;
    engines.push_back(std::make_unique<Evaluator>(argv[1]));
    Search search(false,recall,engines,rng);
    search.construct(pool,0);
    assert(!search.rescore(pool,0).eligible);
    search.lost_piece=target;
    search.hard_deadline=now();
    assert(search.rescore(pool,0).timeout);
    search.hard_deadline=infinity;
    auto scored=search.rescore(pool,0);
    assert(scored.applied && scored.boards==1 && scored.changed && !scored.timeout);
    result.set("fixtureChangedLeaves",scored.changed);
    std::cout<<result.json()<<std::endl;
}
