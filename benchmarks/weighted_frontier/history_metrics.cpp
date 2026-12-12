// Post-seal diagnostic aggregation. No referee truth is supplied to inference.
#include "../../native/belief.cpp"
#include <map>
#include <set>
#include <cmath>
#include <iomanip>
thread_local std::string summary_text,summary_error;
extern "C" const char* wf_metrics_error(){return summary_error.c_str();}
extern "C" const char* wf_metrics(const char* data,int white,const char* view) {
    try {
        initialize();const bool side=white!=0;Evidence evidence(view,side);
        std::array<long double,64> king{};std::array<std::array<long double,7>,64> pieces{};
        std::map<std::string,long double> risks;std::set<std::string> expected;long double total=0;size_t rows=0;
        std::istringstream input(data);std::string line;
        while(std::getline(input,line)) {
            const auto at=line.find('\t');if(at==std::string::npos)throw std::runtime_error("malformed weighted board");
            const State b=from_fen(line.substr(0,at));const long double mass=std::stold(line.substr(at+1));
            if(!(mass>0) || !std::isfinite(mass) || b.turn!=side || !evidence.matches(b))throw std::runtime_error("invalid private forecast board");
            U k=b.pieces[5]&b.colors[!side];if(__builtin_popcountll(k)!=1)throw std::runtime_error("missing opponent king");
            king[__builtin_ctzll(k)]+=mass;
            for(int sq=0;sq<64;++sq)pieces[sq][(b.colors[!side]&bit(sq))?b.kind(sq)+1:0]+=mass;
            std::set<std::string> legal;
            moves(b,side,[&](Move m){
                const auto action=uci(m);legal.insert(action);State c=::apply(b,m);U ours=c.pieces[5]&c.colors[side];
                const bool exposed=!ours || attacked(c,__builtin_ctzll(ours),!side);
                risks[action]+=mass*exposed;
            });
            if(!rows)expected=legal;
            else if(legal!=expected)throw std::runtime_error("private root legal menus disagree");
            total+=mass;++rows;
        }
        if(!(total>0))throw std::runtime_error("empty forecast summary");
        std::ostringstream out;out<<std::setprecision(21)<<total<<'\n';
        for(auto v:king)out<<v/total<<' ';out<<'\n';
        for(const auto& square:pieces)for(auto v:square)out<<v/total<<' ';out<<'\n';
        for(const auto& [move,mass]:risks)out<<move<<' '<<mass/total<<'\n';
        summary_text=out.str();return summary_text.c_str();
    } catch(const std::exception& e){summary_error=e.what();return nullptr;}
}
