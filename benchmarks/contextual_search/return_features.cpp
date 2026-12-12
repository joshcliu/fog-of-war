// Features of a possible action, from one board supplied by the player's belief.
#include "../../native/belief.cpp"

namespace {
constexpr std::array<int,5> price = {1,3,3,5,9};

struct Features {
    char move[6];
    double values[15];
};

void describe_side(const State& board, bool own, double* out) {
    int material = 0, attacked_material = 0, undefended = 0;
    for (int piece = 0; piece < 5; ++piece) {
        U men = board.pieces[piece] & board.colors[own];
        material += price[piece] * __builtin_popcountll(men);
        while (men) {
            const int sq = pop(men);
            if (attacked(board, sq, !own)) {
                attacked_material += price[piece];
                if (!attacked(board, sq, own)) undefended += price[piece];
            }
        }
    }
    const U king = board.pieces[5] & board.colors[own];
    if (!king) throw std::runtime_error("king missing on a live input");
    const int king_sq = __builtin_ctzll(king);
    U nearby = kings[king_sq];
    int dangerous_neighbors = 0;
    while (nearby) dangerous_neighbors += attacked(board, pop(nearby), !own);
    out[0] = material;
    out[1] = attacked_material;
    out[2] = undefended;
    out[3] = attacked(board, king_sq, !own);
    out[4] = dangerous_neighbors;
    out[5] = __builtin_popcountll(visible(board, own));
}
}

// A player with a live decision may already have ruled out terminal sampled worlds.
extern "C" int action_world_features(const char* fen, const char* view, const char* only,
                                     Features* output, int capacity) {
    try {
        initialize();
        const State root = from_fen(fen);
        const bool actor = root.turn;
        if (observation(root, actor) != view) return 0;
        if (!survived(root,!actor) || root.halfmove >= 100) return 0;
        int count = 0;
        moves(root, actor, [&](Move m) {
            const std::string action = uci(m);
            if (*only && action != only) return;
            if (count >= capacity) throw std::runtime_error("menu overflow");
            auto& item = output[count++];
            std::strcpy(item.move,action.c_str());
            const State after = ::apply(root,m);
            describe_side(after, actor, item.values);
            describe_side(after, !actor, item.values+6);
            item.values[12] = attacked(after,m.to,!actor);
            item.values[13] = attacked(after,m.to,actor);
            item.values[14] = after.halfmove;
        });
        return count;
    } catch (const std::exception&) {
        return -1;
    }
}
