#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

Vec score(Evaluator& e, const State& board, double end=infinity) {
    auto moves=actions(board);
    std::vector<State> children;
    for (auto m:moves) children.push_back(::apply(board,m));
    return e.children(board,moves,children,end);
}

int main(int argc,char** argv) {
    if(argc!=2) return 2;
    initialize();
    Evaluator serial(argv[1]), trial(argv[1]);
    serial.track_requests=trial.track_requests=true;
    Pool pool(true,32);
    auto start=pool.states.front();
    auto e4=::apply(start,parse_move("e2e4"));
    auto d4=::apply(start,parse_move("d2d4"));
    auto e5=::apply(e4,parse_move("e7e5"));
    assert(score(serial,start)==score(trial,start));
    assert(score(serial,e4)==score(trial,e4));
    auto receipt=trial.receipt;
    trial.begin_prefix();
    score(trial,d4);
    // Exercise replacement of the bounded cache as well as insertions.
    trial.clear_score_cache();
    score(trial,e5);
    trial.finish_prefix(false);
    assert(trial.cache==serial.cache && trial.calls==serial.calls && trial.receipt==receipt && trial.restoring);
    assert(score(serial,e5)==score(trial,e5));
    assert(trial.restores==1 && trial.receipt==serial.receipt && trial.cache==serial.cache);
    trial.begin_prefix();
    assert(score(serial,d4)==score(trial,d4));
    trial.finish_prefix(true);
    assert(trial.receipt==serial.receipt && trial.calls==serial.calls);
    assert(trial.cache==serial.cache);
    // Force an actual UCI interruption after go depth 1 was sent.
    auto nf3=::apply(start,parse_move("g1f3"));
    trial.begin_prefix(); trial.timeout=-1;
    bool interrupted=false;
    try { score(trial,nf3); } catch(const Deadline&) { interrupted=true; }
    trial.timeout=10; trial.finish_prefix(false);
    assert(interrupted && trial.restoring);
    bool replay_interrupted=false;
    try { score(trial,nf3,now()-1.); } catch(const Deadline&) { replay_interrupted=true; }
    assert(replay_interrupted && trial.restoring);
    assert(score(serial,nf3)==score(trial,nf3));
    assert(trial.restores==2 && trial.receipt==serial.receipt && trial.calls==serial.calls);
    assert(trial.cache==serial.cache);
    std::cout<<"Real UCI: commit, discard after cache clear, interrupted request and interrupted restore all match serial.\n";
}
