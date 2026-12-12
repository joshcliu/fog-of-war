#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
#include <iostream>
using namespace obscuro;

int main(){
    initialize();
    Pool anchor(false,100000);
    State truth=anchor.states[0];
    observe_pool(anchor,observation(truth,false));
    truth=apply(truth,parse_move("e2e4"));
    observe_pool(anchor,observation(truth,false));
    assert(anchor.states.size()>1);
    ClockTracker tracker(anchor,32);
    auto move=parse_move("d7d5");
    tracker.append(true,uci(move));
    DeepFirst split(123),continuous(123);
    assert(split.find(anchor,tracker,infinity,1000,1).empty());
    truth=apply(truth,move);
    tracker.append(false,observation(truth,false));
    truth=apply(truth,parse_move("e4d5"));
    tracker.append(false,observation(truth,false));
    Pool oracle=anchor;
    for(const auto& op:tracker.queue){
        if(op.move)move_pool(oracle,op.text);else observe_pool(oracle,op.text);
    }
    auto expected=continuous.find(anchor,tracker,infinity,1000);
    assert(!expected.empty());
    ClockLayer::Boards exact(oracle.states.begin(),oracle.states.end());
    for(const auto& w:expected)assert(exact.count(w));
    std::vector<State> got;
    for(int n=0;n<100000 && (!split.path.empty() || split.roots_seen<anchor.states.size());++n){
        auto v=split.find(anchor,tracker,infinity,1000,1);
        got.insert(got.end(),v.begin(),v.end());
    }
    assert(ClockLayer::Boards(got.begin(),got.end())==ClockLayer::Boards(expected.begin(),expected.end()));
    tracker.append(false,std::string(64,'?'));
    DeepFirst impossible(123);
    assert(impossible.find(anchor,tracker,infinity,1000).empty());
    std::cout<<"verified "<<expected.size()<<" private endpoints from "<<anchor.states.size()
             <<" parents, including one-unit pauses, appended evidence and impossible observation\n";
}
