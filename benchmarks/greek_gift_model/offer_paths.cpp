// Enumerate complete hidden paths using the defender's observations and own moves.
// The Python referee checks repetition, terminal positions and both players' views.
#include "belief.cpp"
#include <iostream>

struct PathState {
    State board;
    std::string moves_played;
};

int main(int argc, char** argv) {
    if (argc != 2) return 1;
    const std::string who = argv[1];
    if (who != "white" && who != "black") return 1;
    const bool side = who == "white";
    initialize();
    const Pool initial(side, 4096);
    std::vector<PathState> active{{initial.states.front(), ""}};
    std::string known, view;
    int emit;
    for (int ply = 1; std::cin >> known >> view >> emit; ++ply) {
        Evidence evidence(view, side);
        std::vector<PathState> next;
        for (const auto& path : active) {
            bool mover = path.board.turn;
            if ((known != "-") != (mover == side)) return 2;
            moves(path.board, mover, [&](Move move) {
                if (next.size() > 4096 || (mover == side && uci(move) != known)) return;
                auto child = apply(path.board, move);
                if (child.halfmove < 100 && survived(child, mover) && evidence.matches(child)) {
                    next.push_back({child, path.moves_played + " " + uci(move)});
                }
            });
            if (next.size() > 4096) break;
        }
        std::cout << "size " << ply << ' ' << next.size() << '\n';
        if (next.size() > 4096) break;
        if (emit && next.size() >= 2 && next.size() <= 24) {
            for (const auto& path : next) std::cout << "path " << ply << path.moves_played << '\n';
        }
        active.swap(next);
    }
}
