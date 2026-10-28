// Fixed-work parity: only private observations and recorded own actions enter.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc,char** argv){initialize();try{
    if(argc!=3)throw std::runtime_error("Expected engine and enable flag");
    int side;size_t worlds;int rounds;uint64_t seed;std::cin>>side>>worlds>>rounds>>seed;
    Options opt;opt.adaptive=true;opt.parallel=false;opt.budget_model=true;opt.aux_recovery=true;
    opt.worlds=worlds;opt.rounds=rounds;opt.seed=seed;opt.engine=argv[1];
    opt.anytime_search=true;
#ifdef FOW_ADAPTIVE_TIME_AVAILABLE
    opt.adaptive_search_time=std::stoi(argv[2]);
#else
    if(std::stoi(argv[2]))throw std::runtime_error("Parent has no dynamic clock flag");
#endif
    Agent agent(side,opt);std::string line;std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0)agent.observe(line.substr(8));
        else if(line.rfind("move ",0)==0)agent.record_move(parse_move(line.substr(5)));
        else if(line=="solve"){auto move=agent.choose(180);agent.last_metrics.text("move",uci(move));std::cout<<agent.last_metrics.json()<<std::endl;}
        else if(!line.empty())throw std::runtime_error("Invalid private command");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
