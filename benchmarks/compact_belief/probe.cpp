// Only observation strings and our own recorded moves are input to this process.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc,char** argv){initialize();try{
    if(argc!=3)throw std::runtime_error("Expected engine and slice seconds");
    int side;std::cin>>side;double slice=std::stod(argv[2]);
    CompactKnowledge knowledge(side);Fallback fallback(side,9901);RNG random(9902);
    Evaluator evaluator(argv[1]);std::string line;std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0){knowledge.observe(line.substr(8));fallback.observe(line.substr(8));}
        else if(line.rfind("move ",0)==0){auto move=parse_move(line.substr(5));knowledge.record(move,fallback);fallback.record(move);}
        else if(line=="audit"||line=="solve"){
            Metrics m;std::string masks="[",low="[",high="[";auto lo=knowledge.low(),hi=knowledge.high();
            for(int k=0;k<6;k++){
                if(k){masks+=",";low+=",";high+=",";}
                // Strings avoid loss of 64-bit precision in downstream JSON readers.
                masks+=quote(std::to_string(knowledge.possible[k]));low+=std::to_string(lo[k]);high+=std::to_string(hi[k]);
            }
            m.fields["possible"]=masks+"]";m.fields["low"]=low+"]";m.fields["high"]=high+"]";
            m.text("required",std::to_string(knowledge.required));m.set("total",knowledge.total);
            if(line=="solve"){
                auto result=compact_backup(knowledge,fallback,evaluator,random,now()+slice);
                for(auto& item:result.metrics.fields)m.fields[item.first]=item.second;
                m.text("move",uci(result.move));
                // Separate fresh generator run for post-hoc completion auditing.
                CompactScenarios sample(knowledge,fallback,random,now()+slice*.2);sample.generate();
                std::string states="[";bool first=true;
                for(auto* batch:{&sample.ordinary,&sample.stress})for(const auto& state:*batch){
                    if(!first)states+=",";first=false;states+=quote(to_fen(state));
                }m.fields["states"]=states+"]";
                auto legal=candidates(fallback.current,side,fallback.rights,fallback.previous).second;
                std::string moves_="[";for(size_t i=0;i<legal.size();i++){if(i)moves_+=",";moves_+=quote(uci(legal[i]));}
                m.fields["legal"]=moves_+"]";
            }
            std::cout<<m.json()<<std::endl;
        }else if(!line.empty())throw std::runtime_error("Unknown compact private event");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
