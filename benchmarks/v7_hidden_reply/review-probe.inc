#include "exchange.hpp"
int main(){
    initialize();std::cout<<std::setprecision(12);
    std::string line;
    while(std::getline(std::cin,line)){
        std::istringstream row(line);std::string token,mode;row>>mode;
        if(mode!="generic" && mode!="specialist")return 2;
        std::vector<std::string> tokens;
        while(row>>token)tokens.push_back(token);
        auto primary=[](const std::string& token){return token.substr(0,token.find('/'));};
        State board=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        for(size_t i=0;i<tokens.size();++i){
            const Move move=parse_move(primary(tokens[i]));
            auto child=::apply(board,move);
            const size_t sep=tokens[i].find('/');
            if(sep!=std::string::npos){
                auto alt=parse_move(tokens[i].substr(sep+1));
                bool legal=false;
                for(auto m:actions(board)) legal|=uci(m)==uci(alt);
                if(!legal)return 1;
                auto counter=::apply(board,alt);
                auto a=hidden_reply::assess(child),b=hidden_reply::assess(counter);
                double selected=a.mass,parent=b.mass;
#ifdef AUDIT_OBSCURO_RESPONSE
                if(mode=="specialist"){
                    const auto x=response_model::describe(board,move,child);
                    const auto y=response_model::describe(board,alt,counter);
                    selected=x.eligible?obscuro_response_probability(x.features):0.;
                    parent=y.eligible?obscuro_response_probability(y.features):0.;
                }
#else
                if(mode=="specialist")return 3;
#endif
                std::string reply=i+1<tokens.size()?primary(tokens[i+1]):"-";
                auto fatal=[&](const State& s){
                    if(reply=="-" || terminal(s)) return -1;
                    for(auto m:actions(s))if(uci(m)==reply) return int(!survived(::apply(s,m),s.turn));
                    return -1;
                };
                std::cout<<i+1<<' '<<selected<<' '<<parent<<' '<<fatal(child)<<' '<<fatal(counter)
                         <<' '<<a.hidden<<' '<<a.safe<<' '<<(a.likeliest.empty()? "-":a.likeliest)
                         <<' '<<reply_exchange::offered_material(board,move,child)
                         <<' '<<reply_exchange::offered_material(board,alt,counter)<<'\n';
            }
            board=child;
        }
        std::cout<<"end\n";
    }
}
