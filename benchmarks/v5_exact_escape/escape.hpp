// Applied after the normal solver has chosen a move and joined its workers.
#pragma once
namespace obscuro {
struct EscapeDecision {
    Move move;
    size_t examined = 0;
    bool witnessed = false;
    bool certified = false;
    bool expired = false;
};

inline bool loses_king_on_reply(const State& board, Move action) {
    State next = ::apply(board, action);
    if (!(next.pieces[5] & next.colors[!board.turn])) return false;
    U king = next.pieces[5] & next.colors[board.turn];
    return !king || attacked(next, __builtin_ctzll(king), !board.turn);
}

inline EscapeDecision exact_escape(const Pool& belief, Move proposed,
                                   const Info& info, double deadline) {
    EscapeDecision result{proposed};
    if (belief.overflow_updates || belief.states.empty() || info.actions.size() < 2)
        return result;

    // An interrupted scan yields no certificate. Preserve the completed solver move.
    auto risk = [&](Move move) {
        for (const State& board : belief.states) {
            if ((result.examined++ % 32 == 0) && now() >= deadline) {
                result.expired = true;
                return -1;
            }
            if (loses_king_on_reply(board, move)) return 1;
        }
        return 0;
    };
    if (risk(proposed) != 1) return result;
    result.witnessed = true;
    std::vector<size_t> order(info.actions.size());
    std::iota(order.begin(), order.end(), 0);
    std::stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) {
        if (info.rm.strategy[a] != info.rm.strategy[b])
            return info.rm.strategy[a] > info.rm.strategy[b];
        return info.utilities[a] > info.utilities[b];
    });
    for (size_t index : order) {
        Move other = info.actions[index];
        if (other.from == proposed.from && other.to == proposed.to && other.promotion == proposed.promotion)
            continue;
        int danger = risk(other);
        if (danger < 0) break;
        if (danger == 0 && now() < deadline) {
            result.certified = true;
            result.move = other;
            break;
        }
    }
    return result;
}
}
