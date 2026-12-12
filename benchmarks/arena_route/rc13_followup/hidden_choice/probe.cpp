#include "belief.cpp"
#include "runtime.hpp"
#include <set>
#include <map>

using Counts = std::unordered_map<State,int,Hash>;
using Menu = std::vector<Move>;
using Mask = std::array<uint64_t,4>;
struct Attack { Move move; Mask saves; std::vector<std::string> safe; };
static bool same(Move a,Move b) { return a.from==b.from && a.to==b.to && a.promotion==b.promotion; }
static std::string list(const std::vector<std::string>& v) {
    std::string s;
    for(const auto& u:v) s+=u+",";
    return s.empty()?"-":s;
}

void grade(const std::string& id, const State& board, const Counts& prefix, Move played, int ply) {
    std::map<std::string,std::vector<Attack>> groups;
    std::set<std::string> forcing, involved;
    std::string witness;
    for (auto m : obscuro::actions(board)) {
        State child=::apply(board,m);
        if(obscuro::terminal(child))continue;
        auto it=prefix.find(obscuro::repetition_key(child));
        if(it!=prefix.end() && it->second>=2)continue;
        auto menu=obscuro::actions(child);
        if(menu.size()>256)throw std::runtime_error("reply mask capacity");
        Mask escapes{};
        std::vector<std::string> safe;
        std::string observations=observation(child,child.turn)+":";
        for(size_t i=0;i<menu.size();i++){
            std::string reply=uci(menu[i]);
            observations+=reply+",";
            auto response=::apply(child,menu[i]);
            U king=response.pieces[5]&response.colors[child.turn];
            // Capture of the defender king takes precedence over all draw conditions.
            if(king && !attacked(response,__builtin_ctzll(king),board.turn)){
                escapes[i/64]|=uint64_t(1)<<(i%64);
                safe.push_back(reply);
            }
        }
        if(safe.empty()){forcing.insert(uci(m));continue;}
        if(safe.size()==menu.size())continue;
        auto& others=groups[observations];
        for(const auto& alt:others) {
            bool overlap=false;
            for(size_t i=0;i<escapes.size();i++)overlap|=bool(escapes[i]&alt.saves[i]);
            if(overlap)continue;
            involved.insert(uci(alt.move));involved.insert(uci(m));
            if(witness.empty())witness=uci(alt.move)+" "+uci(m)+" "+list(alt.safe)+" "+list(safe);
        }
        others.push_back({m,escapes,std::move(safe)});
    }
    if(!witness.empty() || !forcing.empty()){
        std::vector<std::string> forced(forcing.begin(),forcing.end());
        std::cout<<id<<' '<<ply<<' '<<uci(played)<<' '<<involved.count(uci(played))<<' '
                 <<list(forced)<<' '<<(witness.empty()?"- - - -":witness)<<'\n';
    }
}

int main() {
    initialize();
    std::string id,white,black,move;
    bool side=false;
    while(std::cin>>id>>side){
        State board=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        Counts counts;
        int ply=0;
        while(std::cin>>white && white!="END"){
            if(!(std::cin>>black>>move) || white!=observation(board,true) || black!=observation(board,false))
                throw std::runtime_error("private prefix mismatch "+id);
            auto m=parse_move(move);
            auto menu=obscuro::actions(board);
            if(std::none_of(menu.begin(),menu.end(),[&](Move a){return same(a,m);})) throw std::runtime_error("invalid move");
            counts[obscuro::repetition_key(board)]++;
            if(board.turn==side)grade(id,board,counts,m,ply);
            board=::apply(board,m);ply++;
        }
        if(white!="END")throw std::runtime_error("truncated game");
    }
}
