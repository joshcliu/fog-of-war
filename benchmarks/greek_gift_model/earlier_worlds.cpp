// Read private observations and own moves. For a pair of choices, count their joint immediate risks.
#include "belief.cpp"
#include <array>
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 2) return 1;
    const std::string color = argv[1];
    if (color != "white" && color != "black") return 1;
    const bool side = color == "white";
    initialize();
    Pool pool(side, 250000);
    std::string op, value;
    while (std::cin >> op >> value) {
        if (op == "view") {
            if (value.size() != 64) return 1;
            if (fb_observe(&pool, value.c_str(), 0)) {
                std::cerr << pool.error << '\n';
                return pool.error == "capacity" ? 2 : 3;
            }
        } else if (op == "move") {
            if (fb_move(&pool, value.c_str())) return 4;
        } else if (op == "query") {
            std::string historical, native;
            if (!(std::cin >> historical >> native) || historical == native) return 5;
            const std::array<Move, 2> choices{parse_move(historical), parse_move(native)};
            std::array<size_t, 4> joint{};
            for (const auto& board : pool.states) {
                if (board.turn != side || pool.overflow_updates) return 6;
                unsigned legal = 0;
                moves(board, side, [&](Move m) {
                    const std::string action = uci(m);
                    if (action == historical || action == native) ++legal;
                });
                if (legal != 2) return 7;
                unsigned bin = 0;
                for (unsigned i = 0; i < choices.size(); ++i) {
                    const State after = apply(board, choices[i]);
                    const U king = after.colors[side] & after.pieces[5];
                    if (!king) return 8;
                    if ((after.colors[!side] & after.pieces[5]) && attacked(after, __builtin_ctzll(king), !side))
                        bin |= 1U << i;
                }
                ++joint[bin];
            }
            std::cout << value << ' ' << pool.states.size();
            for (size_t count : joint) std::cout << ' ' << count;
            std::cout << '\n';
        } else return 9;
    }
    return 0;
}
