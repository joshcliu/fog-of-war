#include "belief.cpp"
#include <algorithm>
#include "material_attack.hpp"
#include <cmath>
#include <iostream>

int main() {
    initialize();
    for (const auto& example:std::vector<std::pair<std::string,double>>{
        {"7k/8/8/8/8/8/8/K7 w - - 0 1",.30},
        {"7k/8/8/8/8/8/8/KR6 w - - 0 1",.15},
        {"6qk/8/8/8/8/8/8/K7 w - - 0 1",.45},
        {"7k/8/8/8/8/8/P7/K7 w - - 0 1",.27},
        {"7k/8/8/8/8/8/p7/K7 w - - 0 1",.33},
        {"7k/8/8/8/8/8/8/KQQ5 w - - 0 1",.15}}) {
        State b=from_fen(example.first);
        for(bool white:{false,true}) {
            double want=white?example.second:.6-example.second;
            if(std::abs(material_attack_credit(b,white,.3)-want)>1e-12)return 1;
        }
    }
    std::cout<<"12 colour and material checks passed\n";
}
