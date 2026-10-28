// The process receives no referee board, opponent action, or opponent view.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(){
    initialize();
    try{
        int side,incremental;uint64_t seed;std::cin>>side>>seed>>incremental;
        Options opt;opt.adaptive=true;opt.reliability_fixes=true;opt.support_recovery=true;
        opt.incremental_recovery=incremental;opt.parallel=false;opt.rounds=1;opt.worlds=4;opt.seed=seed;
        Agent bot(side,opt,true);std::string line,current;std::getline(std::cin,line);
        while(std::getline(std::cin,line)){
            if(line.rfind("observe ",0)==0){current=line.substr(8);bot.observe(current);}
            else if(line.rfind("move ",0)==0)bot.record_move(parse_move(line.substr(5)));
            else if(line=="solve"){
                bot.choose(180.);
                if(bot.belief_updates.ready()){
                    if(bot.belief_updates.completed!=bot.support_recovery.journal.size())
                        throw std::runtime_error("Current belief has stale journal cursor");
                    if(bot.belief.states.empty()||!bot.belief.started||bot.belief.pending)
                        throw std::runtime_error("Current belief has invalid phase");
                    for(const auto& state:bot.belief.states)
                        if(state.turn!=bool(side)||observation(state,side)!=current)
                            throw std::runtime_error("Private observation or turn mismatch");
                }
                std::cout<<bot.last_metrics.json()<<std::endl;
            }else if(!line.empty())throw std::runtime_error("Invalid private replay command");
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
