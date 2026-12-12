#include "belief.cpp"
#include "search.hpp"
#include <iostream>
using namespace obscuro;
int main(){
    initialize();
    if(exactEngineEnabled)throw std::logic_error("contract needs independent reference");
    std::vector<SightingRow> rows{
        {0,"prior","xy","left",.5,{.8,.6}}, {1,"prior","xy","right",.5,{.6,.8}}};
    auto a=price_sightings(rows);
    if(std::abs(a[0].delta-.1)>1e-8 || std::abs(a[1].delta-.1)>1e-8)throw std::logic_error("information value");
    rows[1].menu="ab";
    if(price_sightings(rows)[1].delta!=0.)throw std::logic_error("observed menu was suppressed");
    rows[1].menu="xy";rows[1].prior="other";
    if(price_sightings(rows)[0].delta!=0.)throw std::logic_error("different past merged");
    rows[1].prior="prior";rows[1].replyValues=rows[0].replyValues;
    if(price_sightings(rows)[0].delta!=0.)throw std::logic_error("shared defense");
    uint64_t checks=0,rejected=0,samples=0;
    for(const auto& fen:{"r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "4k3/8/8/2PpP3/8/8/8/4K3 w - d6 0 4","4k3/2P4p/7N/8/1r6/8/1p6/4K3 b - - 0 4"}){
        const auto s=from_fen(fen);
        std::set<std::string> observations;
        moves(s,s.turn,[&](Move m){observations.insert(observation(::apply(s,m),!s.turn));});
        for(const auto& view:observations)for(size_t cap:{1,128}){
            Pool reference(!s.turn,cap);reference.started=true;reference.overflow_sample=1;
            reference.spare_limit=2;reference.states.assign(70,s);
            Pool test=reference;
            int ref=fb_observe(&reference,view.c_str(),0.);
            int rc=engineObserve<true,true>(&test,view.c_str(),0.);
            if(rc!=ref || reference.error!=test.error || test.states!=reference.states ||
                test.generated!=reference.generated || test.overflow_updates!=reference.overflow_updates ||
                test.spare_boards!=reference.spare_boards)throw std::logic_error("ordered pool, generation or reserve mismatch");
            rejected+=test.revealRejected;samples+=test.overflow_updates;++checks;
        }
    }
    if(!samples || !rejected)throw std::logic_error("missing branch coverage");
    std::cout<<checks<<" pool checks, "<<samples<<" sampled pools, "<<rejected<<" skips; score contract passed\n";
}
