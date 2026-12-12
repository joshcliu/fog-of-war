#include "belief.cpp"
#include "runtime.hpp"
#include <random>

using namespace obscuro;

constexpr int values[] = {1, 3, 3, 5, 9, 0};

int material_gain(const State& state, Move move) {
    int victim = state.kind(move.to);
    int gain = victim < 0 ? 0 : values[victim];
    if (state.kind(move.from) == 0 && move.to == state.ep && victim < 0 &&
        move.to % 8 != move.from % 8) gain = 1;
    if (move.promotion >= 0) gain += values[move.promotion] - 1;
    return gain;
}

// A passing material reply means declining an exchange. Isolate immediate
// king loss as a separate, lexicographically more serious outcome.
struct Risk { int king, material, gain; };

Risk evaluate(const State& board, Move action) {
    int gain = material_gain(board, action);
    State after = ::apply(board, action);
    auto result = terminal(after);
    if (result) return {int(*result * (board.turn ? 1 : -1) < 0.), 0, gain};
    int worst = 0;
    moves(after, after.turn, [&](Move capture) {
        int victim = after.kind(capture.to);
        if (victim < 1 || victim > 4) return;
        State reply = ::apply(after, capture);
        auto end = terminal(reply);
        if (end) return; // A king-winning reply, if available, already ended after our action.
        int exposed = material_gain(after, capture) - gain;
        if (exposed < 3) return;
        int recoup = 0;
        moves(reply, reply.turn, [&](Move recapture) {
            if (recapture.to != capture.to) return;
            auto recaptured = ::apply(reply, recapture);
            auto final = terminal(recaptured);
            if (final && *final * (board.turn ? 1 : -1) < 0.) return;
            recoup = std::max(recoup, material_gain(reply, recapture));
        });
        worst = std::max(worst, exposed - recoup);
    });
    return {0, int(worst >= 3), gain};
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    initialize();
    Pool pool(std::string(argv[1]) == "white", 4000000);
    std::mt19937_64 rng(std::stoull(argv[2]));
    std::string kind, payload;
    while (std::cin >> kind >> payload) {
        if (kind == "view") {
            if (payload.size() != 64 || fb_observe(&pool, payload.c_str(), 0.)) return 3;
        } else if (kind == "move") {
            if (fb_move(&pool, payload.c_str())) return 4;
        } else if (kind == "count") {
            if (pool.states.size() != std::stoul(payload) || pool.overflow_updates) return 5;
        } else return 6;
    }
    const auto menu = actions(pool.states.at(0));
    std::vector<size_t> indices(pool.states.size());
    std::iota(indices.begin(), indices.end(), 0);
    std::shuffle(indices.begin(), indices.end(), rng);
    indices.resize(std::min<size_t>(128, indices.size()));
    std::cout << indices.size() << " " << pool.states.size() << "\n";
    std::vector<Risk> totals(menu.size(), {0, 0, 0});
    for (size_t i = 0; i < indices.size(); ++i) {
        const auto& board = pool.states[indices[i]];
        auto board_menu = actions(board);
        if (board_menu.size() != menu.size()) return 7;
        if (i < 2) std::cout << "board " << to_fen(board) << "\n";
        for (size_t j = 0; j < menu.size(); ++j) {
            if (uci(board_menu[j]) != uci(menu[j])) return 8;
            auto risk = evaluate(board, menu[j]);
            if (i && risk.gain != totals[j].gain) return 9;
            totals[j].king += risk.king;
            totals[j].material += risk.material;
            totals[j].gain = risk.gain;
            if (i < 2) std::cout << "w " << uci(menu[j]) << " " << risk.king << " " << risk.material << " " << risk.gain << "\n";
        }
    }
    for (size_t j = 0; j < menu.size(); ++j)
        std::cout << "a " << uci(menu[j]) << " " << totals[j].king << " " << totals[j].material << " " << totals[j].gain << "\n";
}
