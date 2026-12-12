// Included after the frozen native plan solver. A defended plan is evaluated
// with the exact same contingent actions as the original plan.
namespace refutation {
using namespace options;

constexpr int values[] = {1, 3, 3, 5, 9, 1000};

struct Sight {
    U known;
    State position;

    explicit Sight(const State& full) : known(visible(full, full.turn)), position(full) {
        for (auto& pieces : position.pieces) pieces &= known;
        for (auto& side : position.colors) side &= known;
        position.promoted &= known;
        position.rights = 0; // Castling is never a target-square capture.
    }
};

U sources(const State& board, bool side, int target, U known) {
    const U barriers = board.occupied() | ~known;
    return board.colors[side] & (
        (pawns[!side][target] & board.pieces[0]) |
        (knights[target] & board.pieces[1]) |
        (kings[target] & board.pieces[5]) |
        (slides(target,barriers,true,false) & (board.pieces[2] | board.pieces[4])) |
        (slides(target,barriers,false,true) & (board.pieces[3] | board.pieces[4])));
}

bool unsafe(const State& after, bool side, U known) {
    const U king = after.pieces[5] & after.colors[side];
    return king && sources(after,!side,__builtin_ctzll(king),known);
}

// Negamax for an exchange the defender can trace from its current view.
// Passing is available; the search measures material that can be won by force
// within the visible exchange, under this abstraction of unknown squares.
int recapture(const State& state, int target, U known, int remaining) {
    if (!remaining) return 0;
    const int victim = state.kind(target);
    U attackers = sources(state,state.turn,target,known);
    int best = 0;
    while (attackers) {
        const int from = pop(attackers);
        const bool promotes = state.kind(from)==0 && (target/8==(state.turn ? 7 : 0));
        for (int promo=promotes?1:-1; promo <= (promotes?4:-1); ++promo) {
            const State child = ::apply(state,{from,target,promo});
            if (unsafe(child,state.turn,known)) continue;
            if (victim==5) return values[5];
            const int gain = values[victim] + (promotes ? values[promo]-1 : 0);
            best = std::max(best,gain-recapture(child,target,known,remaining-1));
        }
    }
    return best;
}

int best_exchange(const State& board, const std::vector<Move>& choices,
                  const std::vector<Reply>& behavioral, std::vector<int>& scores) {
    const Sight sight(board);
    scores.assign(choices.size(),0);
    int best = 0;
    for (size_t i=0; i<choices.size(); ++i) {
        const Move move=choices[i];
        if (!behavioral[i].mass) continue;
        const int victim=sight.position.kind(move.to);
        const bool ep = victim<0 && sight.position.kind(move.from)==0 &&
                        move.to==board.ep && (move.from%8!=move.to%8);
        const int gain=(victim<0 ? int(ep) : values[victim]) +
                       (move.promotion<0 ? 0 : values[move.promotion]-1);
        if (gain<3) continue;
        const State child=::apply(sight.position,move);
        if (unsafe(child,board.turn,sight.known)) continue;
        scores[i]=gain-recapture(child,move.to,sight.known,3);
        best=std::max(best,scores[i]);
    }
    return best;
}

bool specialize(const State& board, const std::vector<Move>& choices, std::vector<Reply>& replies) {
    std::vector<int> scores;
    const int best=best_exchange(board,choices,replies,scores);
    if (best<3) return false;
    double norm=0;
    for (size_t i=0; i<replies.size(); ++i) if (scores[i]==best) norm+=replies[i].mass;
    for (size_t i=0; i<replies.size(); ++i) {
        replies[i].mass = scores[i]==best ? replies[i].mass/norm : 0.;
    }
    return true;
}

bool terminal(const State& state, bool hero, double& value) {
    if (can_take_king(state)) { value=state.turn==hero?1.:-1.; return true; }
    if (state.halfmove>=100) { value=0.; return true; }
    return false;
}

double final_reply(const State& b,bool hero,const double* logits,const double* head,
                   bool stress,bool& triggered) {
    double value;
    if (terminal(b,hero,value)) return value;
    const auto moves=menu(b);
    if (moves.empty()) return b.turn==hero ? -1. : 1.;
    auto replies=responses(b,moves,logits,head);
    triggered=stress && specialize(b,moves,replies);
    double result=0.;
    for (const Reply& reply:replies) {
        if (!reply.mass) continue;
        const State& s=reply.board;
        if (!terminal(s,hero,value)) {
            const U k=s.pieces[5]&s.colors[s.turn];
            const bool king_step=k && (kings[__builtin_ctzll(k)] & ~s.colors[s.turn]);
            value= !king_step && menu(s).empty() ? -1. : board_value(s,hero);
        }
        result+=reply.mass*value;
    }
    return result;
}
}

extern "C" int refutation_witness(const char* fen,const double* logits,const double* head,
                                  int* move_keys,int* scores_out,int capacity) {
    using namespace refutation;
    try {
        initialize();
        const State b=from_fen(fen);
        const auto legal=menu(b);
        if (legal.empty() || int(legal.size())>capacity) return -1;
        const auto replies=responses(b,legal,logits,head);
        std::vector<int> scores;
        best_exchange(b,legal,replies,scores);
        for (size_t i=0;i<legal.size();++i) { move_keys[i]=key(legal[i]); scores_out[i]=scores[i]; }
        return int(legal.size());
    } catch (const std::exception&) { return -1; }
}

extern "C" int refutation_value(const char* const* fens,int n,const char* view,const char* action,
                                const double* weights,const double* logits,const double* head,
                                const options::Recommendation* table,int count,int stress,double seconds,double* stats) {
    using namespace refutation;
    try {
        initialize();
        Budget budget(seconds);
        std::map<std::pair<std::string,std::string>,Move> policy;
        for (int i=0;i<count;++i) policy.emplace(std::make_pair(table[i].first,table[i].second),parse_move(table[i].move));
        double value=0.,total=0.,first_special=0.,last_special=0.;
        const Move own=parse_move(action);
        for (int i=0;i<n;++i) {
            budget.check();
            const State root=from_fen(fens[i]);
            const bool hero=root.turn;
            double utility;
            if (observation(root,hero)!=view) return -1;
            if (terminal(root,hero,utility) || menu(root).empty()) continue;
            if (!(weights[i]>0)) return -1;
            total+=weights[i];
            const State after=::apply(root,own);
            if (terminal(after,hero,utility)) { value+=weights[i]*utility; continue; }
            const auto choices=menu(after);
            if (choices.empty()) { value+=weights[i]; continue; }
            const auto first=observation(after,hero);
            auto replies=responses(after,choices,logits,head);
            if (stress && specialize(after,choices,replies)) first_special+=weights[i];
            for (const auto& reply:replies) {
                if (!reply.mass) continue;
                budget.check();
                const State& child=reply.board;
                const double w=weights[i]*reply.mass;
                if (terminal(child,hero,utility)) { value+=w*utility; continue; }
                const auto moves=menu(child);
                if (moves.empty()) { value-=w; continue; }
                const auto found=policy.find({first,observation(child,hero)});
                if (found==policy.end() || std::none_of(moves.begin(),moves.end(),[&](Move m){return key(m)==key(found->second);})) return -1;
                bool triggered=false;
                value+=w*final_reply(::apply(child,found->second),hero,logits,head,stress,triggered);
                if (triggered) last_special+=w;
            }
        }
        if (!total) return -1;
        stats[0]=value/total; stats[1]=first_special/total; stats[2]=last_special/total;
        return 1;
    } catch (const TimedOut&) {return 0;} catch (const std::exception&) {return -1;}
}
