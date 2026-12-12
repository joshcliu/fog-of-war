#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;

int main(){
    initialize();
    std::string fen;
    while(std::getline(std::cin,fen)){
        auto s=from_fen(fen);
        auto outcome=terminal(s);
        std::cout<<(!outcome && forced_king_loss(s))<<'\n';
    }
}
