// First opposing move and the private observation that Fogitos would receive.
namespace first_reply {
using namespace options;

struct Edge {
    char move[6], view[65], fen[256];
    double prior, value;
    int terminal;
};

bool finished(const State& b, bool hero, double& value) {
    if (can_take_king(b)) { value = b.turn == hero ? 1. : -1.; return true; }
    if (b.halfmove >= 100) { value = 0.; return true; }
    if (menu(b).empty()) { value = b.turn == hero ? -1. : 1.; return true; }
    return false;
}
}

extern "C" int fr_edges(const char* fen, const char* own_view, const char* action, const double* odds,
                        const double* head, char* first, char* opponent_before, char* opponent_after,
                        double* terminal, first_reply::Edge* edges, int capacity) {
    using namespace first_reply;
    try {
        initialize();
        const State board=from_fen(fen);
        const bool hero=board.turn;
        if (observation(board,hero)!=own_view) return -1;
        if (finished(board,hero,*terminal)) return -2;
        const Move move=parse_move(action);
        const auto legal=menu(board);
        if (std::none_of(legal.begin(),legal.end(),[&](Move m){return key(m)==key(move);})) return -1;
        const State after=::apply(board,move);
        if (finished(after,hero,*terminal)) return 0;
        copy_string(observation(after,hero),first,65);
        copy_string(observation(board,!hero),opponent_before,65);
        copy_string(observation(after,!hero),opponent_after,65);
        const auto moves=menu(after);
        if (int(moves.size())>capacity) return -1;
        const auto replies=responses(after,moves,odds,head);
        for (size_t i=0;i<moves.size();++i) {
            const auto& child=replies[i].board;
            Edge& out=edges[i];
            copy_string(uci(moves[i]),out.move,sizeof out.move);
            out.prior=replies[i].mass;
            out.terminal=finished(child,hero,out.value);
            if (!out.terminal) {
                out.value=board_value(child,hero);
                copy_string(observation(child,hero),out.view,sizeof out.view);
                copy_string(to_fen(child),out.fen,sizeof out.fen);
            }
        }
        return int(moves.size());
    } catch (const std::exception&) { return -1; }
}

// Every parent leading to the same private observation shares one following move.
extern "C" int fr_deepen(const char* const* fens,const double* mass,int n,const char* view,
                         const double* odds,const double* head,double seconds,double* result,int* chosen) {
    using namespace options;
    try {
        Budget budget(seconds);
        Group g;
        for (int i=0;i<n;++i) {
            budget.check();
            const State b=from_fen(fens[i]);
            if (observation(b,b.turn)!=view || !(mass[i]>0)) return -1;
            g.add(b,mass[i],menu(b),odds,head,budget);
        }
        if (g.values.empty()) return -1;
        auto best=std::max_element(g.values.begin(),g.values.end(),[](auto& a,auto& b){return a.second<b.second;});
        *chosen=best->first;
        *result=best->second;
        return 1;
    } catch (const TimedOut&) {return 0;} catch (const std::exception&) {return -1;}
}
