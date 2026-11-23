#include "exchange.hpp"

int main(){
    initialize();
    std::string fen,a,b;
    std::cout<<std::setprecision(15);
    while(std::getline(std::cin,fen) && std::getline(std::cin,a) && std::getline(std::cin,b)){
        auto board=from_fen(fen);
        const auto menu=actions(board);
        for(const auto& label:{a,b}){
            auto action=parse_move(label);
            if(std::none_of(menu.begin(),menu.end(),[&](Move m){return uci(m)==label;}))return 1;
            State next=::apply(board,action);
            const auto end=terminal(next);
            const auto event=response_model::describe(board,action,next);
            double p=event.eligible?obscuro_response_probability(event.features):0.;
            const int drop=reply_exchange::offered_material(board,action,next);
            const double value=end?*end*(board.turn?1:-1):0.;
            std::cout<<p<<" "<<(value<0)<<" "<<(value>0)<<" "<<drop<<"\n";
        }
    }
}
