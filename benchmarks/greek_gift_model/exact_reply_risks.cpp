// Offline queries on frozen v7's entire private belief, before any root draw.
#include "belief.cpp"
#include <iostream>
#include <map>

int main() {
    initialize();
    Pool pool(true, 250000);
    std::string command, arg;
    while (std::cin >> command >> arg) {
        if (command == "view") {
            if (arg.size() != 64 || fb_observe(&pool, arg.c_str(), 0)) {
                std::cerr << pool.error << "\n";
                return 2;
            }
        } else if (command == "move") {
            if (fb_move(&pool, arg.c_str())) return 3;
        } else if (command == "count") {
            if (pool.states.size() != std::stoul(arg)) return 4;
        } else if (command == "query") {
            std::map<std::string, std::pair<size_t, size_t>> totals;
            for (const auto& board : pool.states) {
                if (!board.turn) return 5;
                moves(board, true, [&](Move move) {
                    const auto next = apply(board, move);
                    U king = next.colors[true] & next.pieces[5];
                    U enemy = next.colors[false] & next.pieces[5];
                    auto& entry = totals[uci(move)];
                    ++entry.first;
                    if (king && enemy && attacked(next, __builtin_ctzll(king), false))
                        ++entry.second;
                });
            }
            std::cout << arg << ' ' << pool.states.size();
            for (const auto& [move, counts] : totals) {
                if (counts.first != pool.states.size()) return 6;
                std::cout << ' ' << move << '=' << counts.second;
            }
            std::cout << '\n';
        } else if (command == "audit") {
            // Referee placement only labels the completed query and never updates the pool.
            const auto truth = from_fen(arg + " w - - 0 1");
            size_t matches = 0;
            for (const auto& board : pool.states)
                if (board.colors == truth.colors && board.pieces == truth.pieces) ++matches;
            std::cout << "placements " << matches << '\n';
        } else return 7;
    }
}
