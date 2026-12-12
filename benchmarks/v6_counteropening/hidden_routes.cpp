// Mine attacks for which an archived defender received its original private history.
#include "belief.cpp"
#include <iostream>

struct Replay {
    bool attacker;
    size_t index;
    std::vector<std::string> sight, recorded;
    std::vector<std::string> route;
    size_t nodes = 0;

    void visit(const State& board, size_t ply, int active, U visited) {
        ++nodes;
        if (ply >= recorded.size() || observation(board, !attacker) != sight[ply]) return;
        if (board.turn != attacker) {
            // Only the defender's own submitted move is used on this branch.
            const Move wanted = parse_move(recorded[ply]);
            bool found = false;
            moves(board, board.turn, [&](Move move) {
                if (move.from != wanted.from || move.to != wanted.to ||
                    move.promotion != wanted.promotion) return;
                found = true;
                const State child = apply(board, move);
                if (!survived(child, board.turn)) {
                    std::cout << index;
                    for (const auto& action : route) std::cout << ' ' << action;
                    std::cout << '\n';
                } else if (route.size() < 5) {
                    visit(child, ply + 1, active, visited);
                }
            });
            if (!found) throw std::runtime_error("Identical defender sight had an illegal recorded move");
            return;
        }

        if (route.size() >= 5) return;
        moves(board, board.turn, [&](Move move) {
            if (route.size() == 1 && (board.kind(move.from) < 1 || board.kind(move.from) > 4)) return;
            if (active >= 0 && (move.from != active || (visited & bit(move.to)))) return;
            const State child = apply(board, move);
            if (!survived(child, board.turn)) return;
            bool track = !route.empty();
            route.push_back(uci(move));
            visit(child, ply + 1, track ? move.to : -1,
                  track ? (visited | bit(move.from) | bit(move.to)) : 0);
            route.pop_back();
        });
    }
};

int main() {
    initialize();
    const State initial = Pool(true, 1).states.front();
    size_t index, plies;
    int white;
    size_t visited = 0;
    while (std::cin >> index >> white >> plies) {
        Replay game{white != 0, index, {}, {}, {}};
        for (size_t i = 0; i < plies; ++i) {
            std::string sight, action;
            if (!(std::cin >> sight >> action) || sight.size() != 64) return 2;
            game.sight.push_back(sight);
            game.recorded.push_back(action);
        }
        game.visit(initial, 0, -1, 0);
        visited += game.nodes;
    }
    std::cerr << visited << '\n';
}

