#include "belief.cpp"
#include "adaptive.hpp"
#include <limits>
using namespace obscuro;
void require(bool value, const char* message) {
    if (!value) throw std::runtime_error(message);
}
int main(int argc, char** argv) {
    initialize();
    try {
        require(argc==2,"Expected Stockfish path");
        for (auto [clock,depth] : {std::pair<double,int>{0,1}, {.001,1}, {39.999,1},
                                 {40,2}, {119.999,2}, {120,4}, {180,4}, {600,4}}) {
            require(clock_eval_depth(true,clock)==depth,"Clock threshold");
            require(clock_eval_depth(false,clock)==1,"Fixed default changed");
        }
        for (double bad : {-1.,std::numeric_limits<double>::infinity(),
                            std::numeric_limits<double>::quiet_NaN()}) {
            bool rejected=false;
            try { clock_eval_depth(true,bad); } catch (const std::invalid_argument&) { rejected=true; }
            require(rejected,"Invalid clock accepted");
        }
        Options opt; opt.adaptive=true; opt.eval_depth_clock=true; opt.engine=argv[1];
        opt.parallel=false; opt.worlds=16; opt.rounds=4;
        Agent fixture(true,opt,true);
        auto board=fixture.belief.states[0]; auto moves=actions(board);
        std::vector<State> children;
        for (auto m:moves) children.push_back(apply(board,m));
        Evaluator eval(argv[1]);
        for (int depth : {1,4,2,1,4,2}) {
            eval.set_depth(depth);
            auto scores=eval.children(board,moves,children,now()+5);
            require(scores.size()==moves.size(),"Missing evaluation");
            for (double value:scores) require(std::isfinite(value),"Nonfinite value");
        }
        require(eval.calls==3 && eval.cache.size()==3,"Cache reused a different depth or missed same-depth values");
        for (int depth:{1,2,4}) require(eval.completed_by_depth[depth]==1,"Depth request did not complete");
        eval.cache.clear();eval.set_depth(4);eval.timeout=0;
        bool expired=false;
        try { eval.children(board,moves,children,now()+1); } catch (const Deadline&) { expired=true; }
        require(expired && eval.cache.empty(),"Incomplete search entered cache");
        eval.timeout=1;
        eval.children(board,moves,children,now()+5);
        require(eval.completed_by_depth[4]==2,"Engine did not recover after interrupted depth-4 transaction");
        for (double clock:{.001,.02,39.,100.,180.}) {
            Agent agent(true,opt,clock<1);agent.increment=2;
            agent.observe(observation(board,true));
            auto move=agent.choose(clock);
            require(std::any_of(moves.begin(),moves.end(),[&](Move m){return uci(m)==uci(move);}),"Illegal move");
            require(std::stoi(agent.last_metrics.fields.at("evalDepth"))==clock_eval_depth(true,clock),"Agent used wrong depth");
            if (clock<.02) require(agent.fallbacks==1 && agent.search->iterations==0,"Emergency search was attempted");
            if (clock>1) {
                uint64_t completed=0;
                for(auto& e:agent.evaluators)completed+=e->completed_by_depth[clock_eval_depth(true,clock)];
                require(completed>0,"Requested depth never evaluated");
                require(agent.fallbacks==0,"Ordinary depth integration fell back");
            }
        }
        std::cout<<"Thresholds, fixed default, depth-aware cache, interrupted UCI recovery, emergencies and real-engine depths 1/2/4 passed\n";
    } catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
