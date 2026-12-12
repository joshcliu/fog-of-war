// Enumerate what the acting player sees following one chosen action and all modeled replies.
#include "history.cpp"

struct BranchView {
    char after_own[65], after_reply[65], reply[6];
    int end; // 0 live, 1 actor win, 2 actor loss, 3 draw
    double probability;
};

int result_for(const State& state, bool hero) {
    const bool actor=state.turn;
    U other_king=state.pieces[5] & state.colors[!actor];
    if (other_king && attacked(state,__builtin_ctzll(other_king),actor)) return actor==hero ? 1 : 2;
    if (state.halfmove>=100) return 3;
    bool any=false;
    moves(state,actor,[&](Move){any=true;});
    return any ? 0 : (actor==hero ? 2 : 1);
}

extern "C" int reply_views(const char* fen,const char* own,const double* logits,const double* head,
                            BranchView* out,int cap) {
    try {
        initialize(); const State root=from_fen(fen); const bool hero=root.turn;
        if (result_for(root,hero)) return 0;
        const auto menu_move=parse_move(own);
        bool found=false;
        moves(root,hero,[&](Move m){if (m.from==menu_move.from && m.to==menu_move.to && m.promotion==menu_move.promotion) found=true;});
        if (!found || cap<1) return -2;
        const auto after=::apply(root,menu_move);
        const auto first=observation(after,hero);
        const int result=result_for(after,hero);
        if (result) {
            copy_string(first,out[0].after_own,65);
            out[0].after_reply[0]=0;out[0].reply[0]=0;out[0].end=result;out[0].probability=1.;
            return 1;
        }
        std::vector<Move> replies;
        moves(after,!hero,[&](Move m){replies.push_back(m);});
        if (int(replies.size())>cap) return -1;
        const auto probs=policy(observation(after,!hero),!hero,replies,logits,head);
        for (size_t i=0;i<replies.size();++i) {
            const auto child=::apply(after,replies[i]);
            copy_string(first,out[i].after_own,65);
            copy_string(observation(child,hero),out[i].after_reply,65);
            copy_string(uci(replies[i]),out[i].reply,6);
            out[i].end=result_for(child,hero);out[i].probability=probs[i];
        }
        return int(replies.size());
    } catch (const std::exception&) {return -1;}
}

