#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

int main(){
    initialize();
    for(bool side:{false,true}){
        Pool live(side,4000000);
        State actual=live.states[0];
        SuffixRecovery rescue;
        rescue.checkpoint(live);
        for(auto text:{"e2e4","e7e5","g1f3","b8c6"}){
            auto frame=observation(actual,side);
            observe_pool(live,frame);
            rescue.suffix.push_back({{},Evidence(frame,side)});
            auto move=parse_move(text);
            if(actual.turn==side){
                move_pool(live,text);
                rescue.suffix.push_back({move,{}});
            }
            actual=::apply(actual,move);
        }
        auto frame=observation(actual,side);
        observe_pool(live,frame);
        rescue.suffix.push_back({{},Evidence(frame,side)});
        const auto expected=std::unordered_set<State,Hash>(live.states.begin(),live.states.end());
        RNG rng(821);
        Pool trial(side,4000000);
        assert(!rescue.recover(trial,now()-1,rng) && trial.states.size()==1);
        assert(rescue.recover(trial,now()+3,rng) && trial.started && !trial.pending);
        for(const State& s:trial.states)assert(expected.count(s));
        assert(trial.states.size()==std::min(size_t(256),expected.size()));
    }
    State position=from_fen("5r2/8/8/8/8/8/5qK1/k7 w - - 0 1");
    assert(Search::exposed(position,parse_move("g2f2")));
    assert(!Search::exposed(position,parse_move("g2h1")));
    // Force the provisional leader, exercise the actual queue and expand its
    // alternative via the normal worker entry point. One board suffices here.
    Options opt;opt.paper_v2=true;opt.verify_replies=true;
    Agent agent(true,opt,true);
    auto& tree=*agent.search;
    Pool pool(true,16);pool.states={position};
    tree.construct(pool,1);
    auto& info=*tree.actual;
    for(size_t i=0;i<info.actions.size();i++) info.rm.strategy[i]=uci(info.actions[i])=="g2f2"?1.:0.;
    tree.prepare_verification(pool,1,now()+1);
    assert(tree.lead_losses==1 && tree.alternative_losses==0 && tree.queued_replies==1);
    RNG rng(19);tree.expand_once(*agent.evaluators.front(),rng);
    assert(tree.verified_replies==1);
}
