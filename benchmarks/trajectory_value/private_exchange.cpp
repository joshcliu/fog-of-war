// Rollouts use the learned private reply model for each seat; true boards are never policy inputs.
#include "../contextual_search/history.cpp"
#include <tuple>

namespace {
struct LineResult {
    double score;
    int length;
    int terminal;
    uint32_t played[8];
};

uint32_t move_key(Move m) {
    return uint32_t(m.from) | (uint32_t(m.to) << 6) | (uint32_t(m.promotion + 1) << 12);
}

State repetition_state(State board, const std::vector<Move>& menu) {
    if (board.ep >= 0) {
        bool available = false;
        for (Move move : menu) {
            available |= move.to == board.ep && (board.pieces[0] & bit(move.from)) &&
                         move.from % 8 != move.to % 8;
        }
        if (!available) board.ep = -1;
    }
    board.fullmove = board.halfmove = 0;
    board.promoted = 0;
    return board;
}

int material(const State& board, bool focal) {
    constexpr int weights[] = {1, 3, 3, 5, 9};
    int value = 0;
    for (int p = 0; p < 5; ++p) {
        value += weights[p] * (__builtin_popcountll(board.pieces[p] & board.colors[focal]) -
                               __builtin_popcountll(board.pieces[p] & board.colors[!focal]));
    }
    return value;
}

std::vector<Move> canonical_menu(const State& board) {
    std::vector<Move> menu;
    moves(board, board.turn, [&](Move m){ menu.push_back(m); });
    std::sort(menu.begin(), menu.end(), [](Move a, Move b) {
        return std::tie(a.from, a.to, a.promotion) < std::tie(b.from, b.to, b.promotion);
    });
    return menu;
}

LineResult simulate(const State& root, Move action, const double* quantiles,
                    const double* logits, const double* head) {
    const bool focal = root.turn;
    const int baseline = material(root, focal);
    State board = root;
    std::array<State, 9> history;
    LineResult result{};
    for (int ply = 0; ply <= 8; ++ply) {
        const U opponent_king = board.pieces[5] & board.colors[!board.turn];
        const bool king_capturable = !opponent_king || attacked(board, __builtin_ctzll(opponent_king), board.turn);
        const auto menu = canonical_menu(board);
        const State key = repetition_state(board, menu);
        const int seen = std::count(history.begin(), history.begin()+ply, key);
        history[ply] = key;
        if (king_capturable || seen >= 2 || board.halfmove >= 100 || menu.empty()) {
            result.terminal = 1;
            if (king_capturable) result.score = board.turn == focal ? 100 : -100;
            else if (seen < 2 && board.halfmove < 100 && menu.empty()) result.score = board.turn == focal ? -100 : 100;
            return result;
        }
        if (ply == 8) {
            result.score = material(board, focal) - baseline;
            return result;
        }
        Move choice = action;
        if (ply == 0) {
            const auto legal = std::any_of(menu.begin(), menu.end(), [&](Move m){ return move_key(m) == move_key(action); });
            if (!legal) throw std::runtime_error("incompatible action");
        } else {
            const auto mass = policy(observation(board, board.turn), board.turn, menu, logits, head);
            double u = quantiles[ply-1];
            if (!(u >= 0 && u < 1)) throw std::runtime_error("invalid quantile");
            size_t i = 0;
            while (i+1 < menu.size() && u >= mass[i]) u -= mass[i++];
            choice = menu[i];
        }
        result.played[result.length++] = move_key(choice);
        board = ::apply(board, choice);
    }
    throw std::runtime_error("invalid horizon");
}
}

extern "C" int exchange_lines(const char* fen, const char* view, const char* action, int count,
                              const double* quantiles, const double* logits, const double* head, LineResult* out) {
    try {
        initialize();
        const auto board = from_fen(fen);
        if (count <= 0 || count > 1024 || observation(board, board.turn) != view) return -1;
        const auto forced = parse_move(action);
        for (int i=0; i<count; ++i) out[i] = simulate(board, forced, quantiles+7*i, logits, head);
        return count;
    } catch (const std::exception&) {
        return -2;
    }
}
