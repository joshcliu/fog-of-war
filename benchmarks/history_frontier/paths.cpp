// One event of a sampled history, using the same private legal-move model as the matched two-ply diagnostic.
#include "../contextual_search/history.cpp"

struct HistoryChild { char fen[256]; char key[160]; double mass; };
std::string history_key(State s) {
    bool ep=false;
    if (s.ep>=0) moves(s,s.turn,[&](Move m){ep |= s.kind(m.from)==0 && m.to==s.ep && m.from%8!=m.to%8 && !(s.occupied()&bit(m.to));});
    if (!ep) s.ep=-1;
    s.promoted=0; s.halfmove=0; s.fullmove=1;
    return to_fen(s);
}
extern "C" int frontier_children(const char* fen, int color, const char* seen, const char* own,
                                 const double* logits, const double* head, HistoryChild* out, int capacity) {
    try {
        initialize();
        const State parent = from_fen(fen);
        const bool side = color != 0, ours = parent.turn == side;
        if (ours != (*own != '\0')) return -2;
        if (!live(parent)) return 0;
        std::vector<Move> menu;
        moves(parent,parent.turn,[&](Move m){ menu.push_back(m); });
        const auto probs = ours ? std::vector<double>{} : policy(observation(parent,parent.turn),parent.turn,menu,logits,head);
        int n=0;
        const Evidence endpoint(seen,side);
        for (size_t i=0;i<menu.size();i++) {
            if (ours && uci(menu[i])!=own) continue;
            const auto next=::apply(parent,menu[i]);
            if (!endpoint.matches(next) || !live(next)) continue;
            if (n>=capacity) return -3;
            copy_string(to_fen(next),out[n].fen,sizeof out[n].fen);
            copy_string(history_key(next),out[n].key,sizeof out[n].key);
            out[n].mass=ours ? 1. : probs[i];
            ++n;
        }
        return n;
    } catch(const std::exception&) { return -1; }
}
