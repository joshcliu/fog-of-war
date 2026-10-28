// Private observations / recorded own moves only. Engine path or '-' for mock.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc,char** argv){initialize();try{
    if(argc!=2)throw std::runtime_error("Expected engine path or -");
    bool mock=std::string(argv[1])=="-";
    int side;double clock,increment;std::cin>>side>>clock>>increment;
    Options opt;opt.adaptive=true;opt.budget_model=true;opt.aux_recovery=true;opt.parallel=false;
    opt.rounds=8;opt.worlds=16;opt.seed=80400001;
    if(!mock)opt.engine=argv[1];
    Agent agent(side,opt,mock);agent.increment=increment;
    std::string line;std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0)agent.observe(line.substr(8));
        else if(line.rfind("move ",0)==0)agent.record_move(parse_move(line.substr(5)));
        else if(line=="warm"||line=="solve"){
            if(line=="solve"){
                agent.options.worlds=4096;agent.options.rounds=0;
                agent.options.parallel=!mock;agent.options.seconds=1.;
                agent.reset_search();
            }
            auto move=agent.choose(line=="warm"?180.:clock);
            agent.last_metrics.text("move",uci(move));
            if(line=="solve")std::cout<<agent.last_metrics.json()<<std::endl;
        }else if(!line.empty())throw std::runtime_error("Bad controller command");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
