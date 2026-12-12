#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc,char** argv){
    if(argc!=2)return 2;
    initialize();
    Evaluator evaluator(argv[1]);
    std::cout<<std::setprecision(17);
    std::string line;
    while(std::getline(std::cin,line)){
        auto tab=line.find('\t');
        if(tab==std::string::npos)throw std::runtime_error("missing move");
        State s=from_fen(line.substr(0,tab));auto wanted=line.substr(tab+1);
        auto options=actions(s);std::vector<State> after;
        for(auto move:options)after.push_back(::apply(s,move));
        auto utilities=evaluator.children(s,options,after);
        size_t i=0;while(i<options.size() && uci(options[i])!=wanted)++i;
        if(i==options.size() || terminal(after[i]))throw std::runtime_error("unexpected move or terminal");
        std::cout<<utilities.at(i)<<'\n';
    }
}
