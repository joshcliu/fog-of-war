// Native v6 frontier utilities for a simulated opponent's complete legal menu.
#include "belief.cpp"
#include "adaptive.hpp"
#include <iomanip>
#include <iostream>
using namespace obscuro;

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    initialize();
    std::string line;
    while (std::getline(std::cin, line)) {
        State board = Pool(true,1).states.front();
        auto trail = std::make_shared<Trail>(Trail{board,{},0});
        std::istringstream stream(line);
        std::string u;
        while (stream >> u) {
            board = apply(board,parse_move(u));
            trail = std::make_shared<Trail>(Trail{board,trail,trail->depth+1});
        }
        auto menu = actions(board);
        std::vector<State> children;
        for (auto action : menu) children.push_back(apply(board,action));
        Evaluator eval(argv[1]);
        auto scores = eval.children(board,menu,children);
        for (size_t i=0; i<menu.size(); ++i) {
            auto next = std::make_shared<Trail>(Trail{children[i],trail,trail->depth+1});
            if (!terminal(children[i]) && repeated(next)) scores[i]=0.;
            std::cout << uci(menu[i]) << " " << std::setprecision(15)
                      << scores[i]*(board.turn?1:-1) << " ";
        }
        std::cout << std::endl;
    }
}
