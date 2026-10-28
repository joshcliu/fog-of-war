// Engineering-only replay with explicit clocks. No hidden board input.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(){initialize();try{
    int side;double clock,increment;std::cin>>side>>clock>>increment;
    Options opt;opt.adaptive=true;opt.budget_model=true;opt.parallel=false;opt.rounds=8;opt.worlds=16;opt.seed=798001;
    Agent agent(side,opt,true);agent.increment=increment;
    std::string line;std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0)agent.observe(line.substr(8));
        else if(line.rfind("move ",0)==0)agent.record_move(parse_move(line.substr(5)));
        else if(line=="warm"||line=="solve"){
            auto move=agent.choose(line=="warm"?180.:clock);agent.last_metrics.text("move",uci(move));
            if(line=="solve")std::cout<<agent.last_metrics.json()<<std::endl;
        }else if(!line.empty())throw std::runtime_error("Bad controller command");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
