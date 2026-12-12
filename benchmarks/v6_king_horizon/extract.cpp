#include "belief.cpp"
#include "geometry.hpp"
#include <iostream>
#include <iomanip>

// One recorded game per input line. Return every hypothetical post-move board
// and both feature vectors so the independent referee log can check alignment.
int main() {
    initialize();
    std::cout << std::setprecision(17);
    std::string line;
    while (std::getline(std::cin,line)) {
        State board=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        std::istringstream input(line);
        std::string action;
        while (input >> action) {
            auto m=parse_move(action);
            auto child=apply(board,m);
            auto before=king_horizon::Position(board);
            auto after=king_horizon::Position(child);
            std::string diagram;
            for(int i=0;i<64;++i){
                int k=child.kind(i);
                diagram+=k<0?'-':char(symbols[k]-((bit(i)&child.colors[1])?32:0));
            }
            std::cout<<diagram<<' '<<observation(child,true)<<' '<<observation(child,false);
            for(bool attacker:{true,false})
                for(auto x:king_horizon::features(board,before,child,after,attacker)) std::cout<<' '<<x;
            std::cout<<'\n';
            board=child;
        }
        std::cout<<"END\n";
    }
}

