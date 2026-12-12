#include "belief.cpp"
#include "adaptive.hpp"
#include "decision_layer.hpp"
#include "capture_review.hpp"
#include <cassert>
using namespace obscuro;
int main() {
    initialize();
    // White bishop takes the pawn on e4; an unseen rook on e8 can take it.
    State danger=from_fen("4r2k/8/8/8/4p3/3B4/8/K7 w - - 0 1");
    State safe=from_fen("7k/8/8/8/4p3/3B4/8/K7 w - - 0 1");
    Move capture=parse_move("d3e4"), quiet=parse_move("d3c2");
    U seen=::visible(danger,true);
    assert(!(seen&bit(60)) && seen==::visible(safe,true));
    assert(capture_review::loss(danger,capture,seen)==2.);
    assert(capture_review::loss(danger,capture,seen|bit(60))==0.);
    auto defended=from_fen("4r2k/8/8/8/4p3/3B1P2/8/K7 w - - 0 1");
    assert(capture_review::loss(defended,capture,::visible(defended,true))==0.);
    auto black=from_fen("k7/8/3b4/4P3/8/8/8/4R2K b - - 0 1");
    assert(capture_review::loss(black,parse_move("d6e5"),::visible(black,false))==2.);
    Pool pool(true,4000);pool.states={safe,danger};pool.weights={.25,.75};
    std::vector<std::pair<State,double>> roots{{safe,1.}};
    auto examine=[&](Vec king,double stop){
        return capture_review::compare(pool,roots,{capture,quiet},{.1,.05},king,0,seen,712,stop);
    };
    auto result=examine({0.,0.},now()+5.);
    assert(result.complete && result.pick==1 && std::abs(result.wider-1.5)<1e-6);
    assert(examine({0.,.01},now()+5.).pick==0);
    assert(!examine({0.,0.},0.).complete);
    roots={{safe,.25},{danger,.75}};
    assert(examine({0.,0.},now()+5.).pick==0);
    roots={{safe,1.}};
    pool.states.assign(3000,safe);pool.states.back()=danger;
    pool.weights.assign(3000,0.);pool.weights.back()=1.;
    result=examine({0.,0.},now()+5.);
    assert(result.complete && result.draws==2048 && result.wider==2. && result.pick==1);
    std::cout<<"Passed hidden, visible, defended, both colors, root coverage, weighted tail, king veto and deadline checks\n";
}
