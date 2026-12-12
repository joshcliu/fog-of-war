// Check whether one candidate attack wins regardless of the opponent's next legal reply.
#include "../../native/belief.cpp"

namespace {
int rank_attack(const State& state, const Move action) {
        const auto after=apply(state,action);
        const U ownKing=after.pieces[5]&after.colors[state.turn];
        if (!ownKing || attacked(after,__builtin_ctzll(ownKing),after.turn)) return -1;
        if (after.halfmove>=100) return 0;
        bool canEscape=false;
        moves(after,after.turn,[&](Move reply){
            if (canEscape) return;
            const auto b=apply(after,reply);
            const U king=b.pieces[5]&b.colors[after.turn];
            canEscape=king && !attacked(b,__builtin_ctzll(king),b.turn);
        });
        return canEscape?0:1;
}
}

extern "C" int attack_moves(const char* fen, char* result, size_t capacity) {
    try {
        initialize();
        const auto state=from_fen(fen);
        std::string table;
        moves(state,state.turn,[&](Move m){
            table += uci(m);
            table += "L-W"[rank_attack(state,m)+1];
            table += '\n';
        });
        if (table.size()+1>capacity) return -2;
        std::memcpy(result,table.c_str(),table.size()+1);
        return 0;
    } catch (const std::exception&) {
        return -3;
    }
}
