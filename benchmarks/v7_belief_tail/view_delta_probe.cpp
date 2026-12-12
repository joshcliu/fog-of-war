#include "belief.cpp"
#include <iomanip>
#include <iostream>

// Compare the shortcut with the original rules on every move against every
// resulting private view, including a view that stays unchanged.
static void contract() {
    uint64_t comparisons = 0;
    for (const char* fen : {
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
        "4k3/8/8/2PpP3/8/8/8/4K3 w - d6 0 4",
        "4k3/8/8/8/2pPp3/8/8/4K3 b - d3 0 4",
        "4k3/2P4p/7N/8/7r/8/1p6/4K3 w - - 0 4",
        "4k3/8/8/8/3q~4/8/R7/4K3 w - - 99 8",
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"
    }) {
        const State start = from_fen(fen);
        std::vector<State> parents{start};
        moves(start, start.turn, [&](Move m) { parents.push_back(apply(start, m)); });
        for (const auto& parent : parents) {
            bool observer = !parent.turn;
            auto previous = observation(parent, observer);
            std::set<std::string> targets{previous};
            std::vector<std::pair<Move, std::string>> replies;
            moves(parent, parent.turn, [&](Move m) {
                auto view = observation(apply(parent, m), observer);
                targets.insert(view);
                replies.emplace_back(m, view);
            });
            for (const auto& target : targets) {
                ViewDelta delta(previous, target.c_str(), observer);
                for (const auto& [move, trueView] : replies) {
                    auto verdict = delta.classify(parent, move);
                    if (verdict != ViewDelta::inspect && (verdict == ViewDelta::sameView) != (trueView == target))
                        throw std::runtime_error("visibility certificate failed at " + to_fen(parent) + " " + uci(move));
                    ++comparisons;
                }
            }
        }
    }
    std::cout << comparisons << '\n';
}

static uint64_t orderedDigest(const std::vector<State>& boards) {
    uint64_t result = 1;
    for (const auto& board : boards) result = (result * 1099511628211ULL) ^ Hash{}(board);
    return result;
}

int main(int argc, char** argv) {
    initialize();
    if (argc == 2 && std::string(argv[1]) == "contract") { contract(); return 0; }
    if (argc != 4) return 2;
    const std::string mode = argv[1];
    if (mode != "delta" && mode != "fast") return 2;
    Pool pool(std::string(argv[2]) == "white", 4000000);
    pool.overflow_sample = pool.spare_limit = 262144;
    pool.overflow_seed = std::stoull(argv[3]);
    std::string line, lastView;
    while (std::getline(std::cin, line)) {
        bool own = line.rfind("move ", 0) == 0;
        bool enemy = !own && pool.started && !pool.pending;
        auto start = Clock::now();
        rejected = reused = 0;
        int rc;
        if (own) rc = fb_move(&pool, line.c_str() + 5);
        else if (mode == "delta" && enemy) {
            ViewDelta delta(lastView, line.c_str(), pool.side);
            rc = engineObserve<true, true, true>(&pool, line.c_str(), 0., &delta);
        } else rc = engineObserve<true, true>(&pool, line.c_str(), 0.);
        if (rc) throw std::runtime_error(pool.error);
        if (!own) lastView = line;
        double seconds = std::chrono::duration<double>(Clock::now() - start).count();
        std::cout << std::setprecision(12) << seconds << ' ' << pool.states.size() << ' '
                  << orderedDigest(pool.states) << ' ' << pool.spare_boards.size() << ' '
                  << orderedDigest(pool.spare_boards) << ' ' << pool.overflow_updates << ' '
                  << pool.generated << ' ' << rejected << ' ' << reused << '\n';
    }
}
