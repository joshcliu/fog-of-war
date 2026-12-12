// Cross-check the saved private-history witnesses with the submitted native rules.
#include "belief.cpp"
#include <iostream>
#include <string>

int main() {
    initialize();
    std::string line;
    while (std::getline(std::cin, line)) {
        State board = Pool(true, 1).states.front();
        std::array<std::string, 2> history;
        for (bool side : {false, true}) history[side] = observation(board, side);
        std::istringstream path(line);
        std::string action;
        while (path >> action) {
            bool found = false;
            Move selected{};
            moves(board, board.turn, [&](Move m) {
                if (uci(m) == action) { found = true; selected = m; }
            });
            if (!found) return 2;
            const bool mover = board.turn;
            history[mover] += " move " + action;
            board = apply(board, selected);
            if (!survived(board, mover) || board.halfmove >= 100) return 3;
            for (bool side : {false, true}) history[side] += " " + observation(board, side);
        }
        std::vector<std::string> menu;
        moves(board, board.turn, [&](Move m) { menu.push_back(uci(m)); });
        std::sort(menu.begin(), menu.end());
        std::cout << to_fen(board) << '\t' << history[0] << '\t' << history[1] << '\t';
        for (const auto& move : menu) std::cout << move << ' ';
        std::cout << '\n';
    }
}
