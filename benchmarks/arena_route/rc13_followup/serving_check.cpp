#include "belief.cpp"
#include "trap_price.hpp"
#include <iomanip>
#include <iostream>

// Replay the same private inputs as the offline fit. Emit only the subset that
// actually changes a quiet leaf in search. Full states here are replay labels.
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    initialize();
    policy::Table table;
    if (!table.load(argv[1])) return 3;
    std::string key, action, view;
    bool defender;
    State world, previous;
    Move last{};
    int ply = 0;
    std::cout << std::setprecision(12);
    while (std::cin >> action) {
        if (action == "GAME") {
            std::cin >> key >> defender;
            world = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
            ply = 0;
            continue;
        }
        std::cin >> view;
        if (view != observation(world, world.turn)) return 4;
        if (ply && world.turn == defender && unseen_cover(world, last)) {
            auto r = reply_hazard(world, table);
            if (r.group == 0) std::cout << key << ' ' << ply << ' ' << quiet_king_loss(previous, world, r) << '\n';
        }
        Move chosen{};
        bool found = false;
        moves(world, world.turn, [&](Move move) {
            if (uci(move) == action) { chosen = move; found = true; }
        });
        if (!found) return 5;
        previous = world;
        last = chosen;
        world = ::apply(world, chosen);
        ++ply;
    }
}
