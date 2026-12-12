#include "belief.cpp"
#include "evaluate.hpp"
#include <iostream>
#include <iomanip>

int main() {
    initialize();
    State board=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    std::cout<<std::setprecision(17);
    for(std::string move:{"e2e4","e7e5","f1c4","b8c6","d1h5","g8f6"}){
        auto child=apply(board,parse_move(move));
        king_horizon::Position before(board),after(child);
        auto w=king_horizon::features(board,before,child,after,true);
        auto b=king_horizon::features(board,before,child,after,false);
        for(auto x:w)std::cout<<x<<' ';
        for(auto x:b)std::cout<<x<<' ';
        for(auto x:king_horizon::forecast(w,b))std::cout<<x<<' ';
        std::cout<<king_horizon::adjust(board,before,child,.37)<<'\n';
        board=child;
    }
}

