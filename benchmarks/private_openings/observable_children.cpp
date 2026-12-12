// Generate the small opening subgame from the same native rules as the private belief.
#include "../../native/belief.cpp"

struct OpeningChild {
    char move[6], fen[160], white[65], black[65];
    int terminal;    // 0 live, 1 White wins, 2 Black wins.
    int material;    // White minus Black, pawns.
};

extern "C" int opening_children(const char* fen, OpeningChild* out, int capacity) {
    try {
        initialize();
        const auto parent=from_fen(fen);
        int count=0;
        moves(parent,parent.turn,[&](Move move) {
            if (count>=capacity) throw std::runtime_error("opening buffer exhausted");
            auto& item=out[count++];
            const auto child=apply(parent,move);
            copy_string(uci(move),item.move,sizeof(item.move));
            copy_string(to_fen(child),item.fen,sizeof(item.fen));
            copy_string(observation(child,true),item.white,sizeof(item.white));
            copy_string(observation(child,false),item.black,sizeof(item.black));
            const auto last_king=child.pieces[5] & child.colors[parent.turn];
            item.terminal=(!last_king || attacked(child,__builtin_ctzll(last_king),child.turn)) ? (child.turn?1:2) : 0;
            if (!item.terminal) {
                bool has_move=false;
                moves(child,child.turn,[&](Move){has_move=true;});
                if (!has_move) item.terminal=child.turn?2:1;
            }
            constexpr int values[]={1,3,3,5,9};
            item.material=0;
            for (int p=0;p<5;p++)
                item.material+=values[p]*(__builtin_popcountll(child.pieces[p]&child.colors[1])
                                      -__builtin_popcountll(child.pieces[p]&child.colors[0]));
        });
        return count;
    } catch (...) { return -1; }
}
