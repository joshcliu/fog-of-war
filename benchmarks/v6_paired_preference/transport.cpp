// Compare the native encoder with the training implementation on exactly the same private roots.
#include "belief.cpp"
#include "adaptive.hpp"
#include "features.hpp"
#include <iomanip>
#include <iostream>

int main() {
    initialize();
    size_t count;
    int game_ply;
    double gap;
    std::string a,b;
    while (std::cin>>count>>game_ply>>gap>>a>>b) {
        preference::WeightedBoards roots;
        for (size_t i=0;i<count;i++) {
            std::string fen;
            double weight;
            if (!(std::cin>>weight)) return 2;
            std::getline(std::cin>>std::ws,fen);
            roots[fen]+=weight;
        }
        const auto result=preference::encode(roots,parse_move(a),parse_move(b),
                                             gap,game_ply,obscuro::infinity);
        if (!result) {std::cout<<"null\n";continue;}
        std::cout<<'[';
        for(size_t j=0;j<result->size();j++)
            std::cout<<(j?",":"")<<std::setprecision(17)<<(*result)[j];
        std::cout<<"]\n";
    }
}
