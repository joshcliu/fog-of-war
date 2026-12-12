// Development-only evaluator diagnosis against private history, using frozen v2.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc,char** argv){initialize();try{
    if(argc!=2)throw std::runtime_error("Expected engine");int side;std::cin>>side;
    CompactKnowledge k(side);Fallback f(side,1);std::string line;std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0){k.observe(line.substr(8));f.observe(line.substr(8));}
        else if(line.rfind("move ",0)==0){auto m=parse_move(line.substr(5));k.record(m,f);f.record(m);}
        else if(!line.empty())throw std::runtime_error("Bad private event");
    }
    Evaluator eval(argv[1]);eval.timeout=.5;int tested=0;double end=now()+90.;
    for(int trial=0;trial<100&&tested<4096&&now()<end;trial++){
        RNG random(84001+trial);CompactScenarios scenarios(k,f,random,std::min(end,now()+.05));scenarios.generate();
        for(auto* batch:{&scenarios.ordinary,&scenarios.stress})for(auto& state:*batch){
            auto legal=actions(state);std::vector<State> children;for(auto m:legal)children.push_back(::apply(state,m));
            try{eval.children(state,legal,children,end);tested++;}
            catch(const std::exception& e){Metrics row;row.text("error",e.what());row.text("fen",to_fen(state));
                row.set("tested",tested);row.set("trial",trial);Metrics moves_;
                for(size_t i=0;i<legal.size();i++){
                    auto terminal_=terminal(children[i]);moves_.fields[uci(legal[i])]=terminal_?number(*terminal_):"null";
                }row.fields["nativeTerminalValues"]=moves_.json();std::cout<<row.json()<<std::endl;return 0;}
        }
    }
    std::cout<<"{\"reproduced\":false,\"tested\":"<<tested<<"}\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
