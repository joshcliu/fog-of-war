// Small-board rules contract for the reveal prefilter, including special moves.
#include "belief.cpp"
#include "runtime.hpp"
#include "deferred.hpp"
#include "family.hpp"
#include <iostream>

static U edited(const State& a,const State& b) {
    U changed=0;
    for(size_t i=0;i<6;i++) changed|=a.pieces[i]^b.pieces[i];
    for(size_t i=0;i<2;i++) changed|=a.colors[i]^b.colors[i];
    return changed;
}
int main(){
    initialize();
    size_t first=0,second=0,castles=0,ep=0,promotions=0;
    for(const char* fen:{
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
        "4k3/8/8/2PpP3/8/8/8/4K3 w - d6 0 4",
        "4k3/8/8/8/2pPp3/8/8/4K3 b - d3 0 4",
        "4k3/2P4p/7N/8/7r/8/1p6/4K3 w - - 0 4",
        "4k3/8/8/8/3q~4/8/R7/4K3 b - - 99 8"}){
        State p=from_fen(fen);
        moves(p,p.turn,[&](Move hidden){
            State s=::apply(p,hidden);
            U f=footprint(p,hidden,p.turn);
            if(edited(p,s)&~f)throw std::runtime_error("uncovered hidden square");
            ++first;castles+=p.kind(hidden.from)==5&&std::abs(hidden.from-hidden.to)==2;
            ep+=p.kind(hidden.from)==0&&hidden.to==p.ep;
            promotions+=hidden.promotion>=0;
            if(!s.pieces[5] || !(s.pieces[5]&s.colors[s.turn]))return;
            moves(s,s.turn,[&](Move known){
                State final=::apply(s,known);
                U both=f|footprint(p,known,s.turn);
                if(edited(p,final)&~both)throw std::runtime_error("family prefilter excluded a true path");
                ++second;
            });
        });
    }
    if(!castles||!ep||!promotions)throw std::runtime_error("missing special move coverage");
    std::cout<<"{\"singleMoveChecks\":"<<first<<",\"twoMoveChecks\":"<<second<<",\"castles\":"<<castles
             <<",\"enPassant\":"<<ep<<",\"promotions\":"<<promotions<<"}\n";
}
