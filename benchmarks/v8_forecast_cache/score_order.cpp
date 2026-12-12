// Compare the shipped evaluator's full move vector under two query histories.
#include "belief.cpp"
#include "runtime.hpp"
using namespace obscuro;
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    initialize();
    Evaluator evaluator(argv[1]);
    std::string fen;
    while (std::getline(std::cin, fen)) {
        const State board = from_fen(fen);
        const auto legal = actions(board);
        std::vector<State> children;
        for (auto move : legal) children.push_back(::apply(board, move));
        evaluator.cache.clear(); // Exercise the UCI engine on every request, retain its own state.
        const auto values = evaluator.children(board, legal, children);
        std::cout << std::setprecision(17);
        for (size_t i=0; i<legal.size(); ++i) std::cout << uci(legal[i]) << '=' << values[i] << ' ';
        std::cout << '\n';
    }
}
