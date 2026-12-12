// Export an unpruned private position for a postgame analysis.
#include "belief.cpp"
#include <iostream>
int main(int argc, char** argv) {
    try {
        if (argc != 2) throw std::runtime_error("expected white or black");
        std::string side = argv[1];
        if (side != "black" && side != "white") throw std::runtime_error("invalid side");
        initialize();
        Pool pool(side == "white", 4000000);
        std::string op;
        while (std::getline(std::cin, op) && op != "end") {
            if (op.size() == 64) {
                if (fb_observe(&pool, op.c_str(), 0.0)) throw std::runtime_error(pool.error);
            } else if (op.rfind("move ", 0) == 0) {
                if (fb_move(&pool, op.substr(5).c_str())) throw std::runtime_error(pool.error);
            } else throw std::runtime_error("invalid private transcript");
        }
        if (op != "end" || pool.overflow_updates) throw std::runtime_error("missing end or pruned pool");
        for (const auto& state : pool.states) std::cout << to_fen(state) << '\n';
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
