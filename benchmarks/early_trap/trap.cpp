// Private-root check for an enemy reply which leaves our side without an escape.
#include "../../native/belief.cpp"

namespace {
bool king_exposed(const State& board, bool side) {
    const U king = board.colors[side] & board.pieces[5];
    return !king || attacked(board, __builtin_ctzll(king), !side);
}
}

// out: immediate exposure, legal enemy replies, replies forcing loss, replies leaving one escape.
// A zeroed count after a safe terminal root means that the enemy cannot force another move.
extern "C" int trap_counts(const char* fen, const char* action, int* out) {
    try {
        initialize();
        std::fill(out, out + 4, 0);
        const State root = from_fen(fen);
        const bool own = root.turn;
        const Move first = parse_move(action);
        bool legal = false;
        moves(root, own, [&](Move m) {
            legal |= m.from == first.from && m.to == first.to && m.promotion == first.promotion;
        });
        if (!legal) return -1;
        const State after = apply(root, first);
        if (king_exposed(after, own)) {
            out[0] = 1;
            return 0;
        }
        if (after.halfmove >= 100) return 0;
        moves(after, !own, [&](Move reply) {
            ++out[1];
            const State next = apply(after, reply);
            if (king_exposed(next, !own) || next.halfmove >= 100) return;
            int escapes = 0;
            moves(next, own, [&](Move defense) {
                if (escapes < 2 && !king_exposed(apply(next, defense), own)) ++escapes;
            });
            if (escapes == 0) ++out[2];
            if (escapes == 1) ++out[3];
        });
        return 0;
    } catch (const std::exception&) {
        return -2;
    }
}
