// Engineering fault injection. Only private observations, own actions and clocks.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(){initialize();try{
    int side;uint64_t seed;std::cin>>side>>seed;
    Options opt;opt.adaptive=true;opt.budget_model=true;opt.parallel=false;
    opt.rounds=2;opt.worlds=16;opt.seed=seed;Agent agent(side,opt,true);
    std::string line;std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0)agent.observe(line.substr(8));
        else if(line.rfind("move ",0)==0)agent.record_move(parse_move(line.substr(5)));
        else if(line.rfind("warm ",0)==0)agent.choose(std::stod(line.substr(5)));
        else if(line.rfind("rescue ",0)==0){
            agent.depleted=true;agent.options.aux_recovery=true;agent.options.worlds=4096;
            auto chosen=agent.choose(std::stod(line.substr(7)));
            auto row=agent.last_metrics;row.text("move",uci(chosen));row.flag("injectedMainFailure",true);
            Metrics support;if(agent.aux_rescue.committed){size_t i=0;for(auto& s:agent.belief.states)support.text(std::to_string(i++),to_fen(s));}
            row.fields["restoredSupport"]=support.json();std::cout<<row.json()<<std::endl;
        }else if(!line.empty())throw std::runtime_error("Bad private command");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
