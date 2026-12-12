// Calculate a conservative upper bound before invoking the private-history reply search.
#include "../../native/belief.cpp"

namespace {
constexpr int values[] = {1, 3, 3, 5, 9, 0};

int victim(const State& s, Move m) {
    if (s.occupied() & bit(m.to)) return m.to;
    if (s.kind(m.from) == 0 && m.to == s.ep && m.from % 8 != m.to % 8)
        return m.to + (s.turn ? -8 : 8);
    return -1;
}

int gained(const State& s, Move m) {
    const int square = victim(s, m);
    const int kind = square < 0 ? -1 : s.kind(square);
    if (square >= 0 && kind < 0) throw std::runtime_error("Missing captured piece");
    const int capture = square < 0 ? 0 : values[kind];
    return capture + (m.promotion < 0 ? 0 : values[m.promotion] - 1);
}

int bound(const State& root, Move action) {
    U landed = bit(action.to);
    if (root.kind(action.from) == 5 && std::abs(action.to - action.from) == 2)
        landed |= bit((action.to + action.from) / 2);
    const State next = apply(root, action);
    if (!survived(next, root.turn) || next.halfmove >= 100) return 0;
    const int earned = gained(root, action);
    int worst = 0;
    moves(next, next.turn, [&](Move reply) {
        const int hit = victim(next, reply);
        if (hit < 0 || !(landed & bit(hit))) return;
        const State after = apply(next, reply);
        if (after.halfmove < 100 && survived(after, next.turn))
            worst = std::max(worst, gained(next, reply) - earned);
    });
    return worst;
}
}

extern "C" int exposure_bound(const char* fen, const char* move) {
    try {
        initialize();
        const State root = from_fen(fen);
        const Move action = parse_move(move);
        bool legal = false;
        moves(root, root.turn, [&](Move m) {
            if (m.from == action.from && m.to == action.to && m.promotion == action.promotion)
                legal = true;
        });
        return legal ? bound(root,action) : -1;
    } catch (const std::exception&) {
        return -1;
    }
}
