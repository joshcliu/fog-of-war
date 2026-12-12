#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;
// Test-only start-position injection; never accepted by the live protocol.
CompactKnowledge fixture(const State& state,bool side){
    CompactKnowledge k(side);k.started=true;k.seen=state;k.current=observation(state,side);
    for(int p=0;p<6;p++)k.possible[p]=state.pieces[p]&state.colors[!side];
    k.total=__builtin_popcountll(state.colors[!side]);
    const int n[]={8,2,2,2,1,1};
    for(int p=0;p<6;p++)k.captured[p]=n[p]-__builtin_popcountll(k.possible[p]);
    Evidence e(k.current,side);k.seen.pieces=e.pieces;k.seen.colors=e.colors;
    return k;
}
int main(){initialize();
    std::vector<std::string> fixtures={
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "4k3/P7/8/8/8/8/7p/4K3 w - - 0 1",
        "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
        "4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 1",
        "3qk3/8/8/3R4/8/8/8/4K3 b - - 0 1"};
    int transitions=0;
    for(const auto& fen:fixtures)for(bool observer:{false,true}){
        State parent=from_fen(fen);parent.turn=!observer;
        auto k=fixture(parent,observer);
        for(auto move:actions(parent)){
            auto child=::apply(parent,move);if(!survived(child,parent.turn))continue;
            auto trial=k;trial.observe(observation(child,observer));
            assert(trial.contains(child));transitions++;
        }
    }
    // Actual protocol from start, all compatible enemy replies at each branch.
    for(bool side:{false,true}){
        State initial=from_fen(fixtures[0]);CompactKnowledge k(side);Fallback f(side,1);
        k.observe(observation(initial,side));f.observe(observation(initial,side));
        std::function<void(State,CompactKnowledge,Fallback,int)> visit;
        visit=[&](State state,CompactKnowledge knowledge,Fallback fallback,int depth){
            if(!depth)return;
            for(auto move:actions(state)){
                State child=::apply(state,move);if(!survived(child,state.turn))continue;
                auto next=knowledge;auto next_f=fallback;
                if(state.turn==side){next.record(move,next_f);next_f.record(move);}
                next.observe(observation(child,side));next_f.observe(observation(child,side));
                assert(next.contains(child));transitions++;
                visit(child,next,next_f,depth-1);
            }
        };visit(initial,k,f,3);
    }
    // Current-only completions, default-independent cheap fallback, no stale policy.
    CompactKnowledge k(true);Fallback f(true,1);State initial=from_fen(fixtures[0]);
    k.observe(observation(initial,true));f.observe(observation(initial,true));RNG random(7);
    CompactScenarios sample(k,f,random,now()+.1);sample.generate();assert(!sample.ordinary.empty());
    for(auto& s:sample.ordinary){
        assert(k.contains(s));assert(Evidence(f.current,true).matches(s));
        auto legal=actions(s);assert(legal.size()==sample.legal.size());
        for(size_t i=0;i<legal.size();i++)assert(uci(legal[i])==uci(sample.legal[i]));
    }
    Evaluator eval("",true);
    auto expired=compact_backup(k,f,eval,random,now()-1);
    assert(expired.metrics.fields.at("compactMode")==quote("knowledge-only"));
    auto completed=compact_backup(k,f,eval,random,now()+.1);
    assert(std::stoi(completed.metrics.fields.at("compactEvaluatedOrdinary"))>0);
    auto interrupted=compact_backup(k,f,eval,random,now()+.1,1);
    assert(interrupted.metrics.fields.at("compactInterrupted")=="true");
    assert(interrupted.metrics.fields.at("compactMode")==quote("abstract-search"));
    assert(std::stoi(interrupted.metrics.fields.at("compactEvaluatedOrdinary"))==1);
    auto next_expired=compact_backup(k,f,eval,random,now()-1);
    assert(next_expired.metrics.fields.at("compactMode")==quote("knowledge-only"));
    // EP metadata is a recent-history constraint, not just a target square.
    // Hidden origin pieces previously caused Stockfish to silently remove EP.
    for(bool side:{false,true}){
        auto before=from_fen(side?"2n1k3/1p6/8/P7/8/8/8/4K3 b - - 0 2":
                                  "4k3/8/8/8/p7/8/1P6/2N1K3 w - - 0 2");
        auto after=::apply(before,parse_move(side?"b7b5":"b2b4"));
        auto tracker=fixture(after,side);int origin=side?49:9;
        tracker.possible[1]|=bit(origin);Fallback fallback(side,1);
        fallback.observe(observation(before,side));fallback.observe(observation(after,side));
        CompactScenarios ep(tracker,fallback,random,now()+.1);ep.generate();
        assert(ep.forbidden==bit(origin));assert(!ep.ordinary.empty());
        for(auto* batch:{&ep.ordinary,&ep.stress})for(auto& state:*batch){
            assert(!(state.occupied()&bit(origin)));assert(state.ep==after.ep);
            assert(Evidence(fallback.current,side).matches(state));
        }
    }
    std::cout<<"compact tests passed: "<<transitions<<" exhaustive transitions\n";
}
