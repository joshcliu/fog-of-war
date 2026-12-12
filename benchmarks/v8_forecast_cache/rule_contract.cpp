#include "belief.cpp"
#include "runtime.hpp"
namespace obscuro {
#include "menus.hpp"
}
using namespace obscuro;
int main() {
    initialize();
    std::vector<std::string> fens={"k3r3/8/8/8/8/8/8/4K2R w K - 0 1","4k2r/8/8/8/8/8/8/K3R3 b k - 0 1",
       "k7/6P1/8/8/8/8/8/4K3 w - - 0 1","k7/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
       "k7/8/8/3pP3/8/8/8/4K3 w - - 0 1","k7/8/8/8/8/8/8/R3K3 w - - 0 1"};
    MenuBank bank;
    for(const auto& fen:fens){
        State b=from_fen(fen);
        bank.emplace(b,make_menu(b,infinity));
        const auto& menu=bank.at(b);
        auto ordinary=actions(b);
        if(ordinary.size()!=menu.moves.size())return 1;
        for(size_t i=0;i<ordinary.size();++i){
            auto child=::apply(b,ordinary[i]);
            if(uci(ordinary[i])!=uci(menu.moves[i]) || !(child==menu.children[i]))return 2;
            for(bool side:{true,false})if(observation(child,side)!=menu.views[i][side])return 3;
        }
    }
    if(bank.size()!=fens.size())return 4;
    auto b=from_fen(fens[0]);b.halfmove++;
    if(bank.count(b))return 5;
    try{bank.emplace(b,make_menu(b,now()-1));return 6;}catch(const Deadline&){}
    if(bank.count(b))return 7;
    std::cout<<"rules, two perspectives, state aliases and deadline publication passed\n";
}
