// Count immediate replies on the full compatible set for two private recommendations.
#include "belief.cpp"
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 2 || (std::string(argv[1]) != "white" && std::string(argv[1]) != "black")) return 1;
    const bool side = std::string(argv[1]) == "white";
    initialize();
    Pool pool(side, 1200000);
    std::string op, text;
    while (std::cin >> op >> text) {
        if (op == "view") {
            if (text.size() != 64 || fb_observe(&pool, text.c_str(), 0)) {
                std::cerr << pool.error << "\n";
                return 2;
            }
        } else if (op == "move") {
            if (fb_move(&pool, text.c_str())) return 3;
        } else if (op == "query") {
            std::string first, second;
            if (!(std::cin >> first >> second)) return 4;
            size_t losses[2] = {};
            const Move options[] = {parse_move(first), parse_move(second)};
            for (const auto& board : pool.states) {
                if (board.turn != side || pool.overflow_updates) return 5;
                unsigned legal = 0;
                moves(board, side, [&](Move m) {
                    const std::string action = uci(m);
                    if (action == first || action == second) ++legal;
                });
                if (legal != 2) return 6;
                for (int i = 0; i < 2; ++i) {
                    const auto after = apply(board, options[i]);
                    const auto king = after.colors[side] & after.pieces[5];
                    const auto enemy = after.colors[!side] & after.pieces[5];
                    if (!king) return 7;
                    if (enemy && attacked(after, __builtin_ctzll(king), !side)) ++losses[i];
                }
            }
            std::cout << text << " " << pool.states.size() << " " << losses[0] << " " << losses[1] << "\n";
        } else return 8;
    }
}
