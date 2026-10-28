// Private input only. Full states are output for a separate post-hoc oracle join.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc,char** argv){initialize();try{
    if(argc!=3)throw std::runtime_error("Expected mode and belief slice seconds");
    int mode=std::stoi(argv[1]),side;double slice=std::stod(argv[2]);std::cin>>side;
    if((mode!=1&&mode!=2)||slice<=0)throw std::runtime_error("Bad private probe options");
    PreservedBelief tracker(side,1000000,mode);Pool published(side,1000000);
    std::string line;std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0)tracker.append(false,line.substr(8));
        else if(line.rfind("move ",0)==0)tracker.append(true,line.substr(5));
        else if(line=="solve"){
            bool current=tracker.update(published,now()+slice);auto m=tracker.metrics();
            std::string states="[",legal="[";
            if(current){
                // Only this offline adapter exports states. Serialization is
                // outside the update timer and is never part of bot decisions.
                for(size_t i=0;i<published.states.size();i++){
                    if(i)states+=",";states+=quote(to_fen(published.states[i]));
                }
                auto list=actions(published.states.front());
                for(size_t i=0;i<list.size();i++){if(i)legal+=",";legal+=quote(uci(list[i]));}
                for(const auto& state:published.states){
                    auto other=actions(state);if(other.size()!=list.size())throw std::runtime_error("Private legal sets differ");
                    for(size_t i=0;i<list.size();i++)if(uci(list[i])!=uci(other[i]))throw std::runtime_error("Private legal sets differ");
                }
            }
            m.fields["states"]=states+"]";m.fields["legal"]=legal+"]";std::cout<<m.json()<<std::endl;
        }else if(!line.empty())throw std::runtime_error("Bad private probe command");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
