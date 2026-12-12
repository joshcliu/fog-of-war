#include "belief.cpp"
#include <iomanip>
#include <iostream>
#include <map>

int balance(const State& s, bool side) {
    const std::array<int, 5> value{1,3,3,5,9};
    int score = 0;
    for (size_t p=0; p<value.size(); ++p) {
        int ours = __builtin_popcountll(s.colors[side] & s.pieces[p]);
        int theirs = __builtin_popcountll(s.colors[!side] & s.pieces[p]);
        score += value[p] * (ours-theirs);
    }
    return score;
}

struct Reply {
    int key;
    bool winning;
    int material;
    bool operator<(const Reply& r) const { return key < r.key; }
};

std::vector<Reply> responses(const State& board, bool actor) {
    std::vector<Reply> out;
    moves(board,!actor,[&](Move m) {
        auto next = apply(board,m);
        out.push_back({((m.from*64+m.to)*8+m.promotion+1), !survived(next,!actor), balance(next,actor)});
    });
    std::sort(out.begin(),out.end());
    return out;
}

struct Baseline {
    State parent;
    std::string opposing_view;
    int material;
    std::vector<Reply> replies;
};

bool viable(const State& after, bool side) {
    return survived(after,side) && after.halfmove < 100;
}

double compare(const std::vector<Baseline>& roots, Move action, bool side) {
    double total = 0;
    size_t gained = 0;
    for (const auto& r : roots) {
        const State after = apply(r.parent,action);
        if (!viable(after,side) || balance(after,side)<r.material || observation(after,!side)!=r.opposing_view)
            return 0;
        auto replies = responses(after,side);
        if (replies.size()!=r.replies.size() || replies.empty()) return 0;
        size_t new_wins = 0;
        for (size_t i=0;i<replies.size();++i) {
            const auto& x = replies[i];
            const auto& y = r.replies[i];
            if (x.key!=y.key || (y.winning && !x.winning)) return 0;
            if (!x.winning && x.material<y.material) return 0;
            new_wins += x.winning && !y.winning;
        }
        gained += new_wins>0;
        total += double(new_wins)/replies.size();
    }
    return gained >= std::min(size_t(2),roots.size()) ? total/roots.size() : 0;
}

std::pair<std::string,double> choose(const Pool& pool, const std::string& native, U seed) {
    std::vector<RankedBoard> ranked;
    for (const auto& board : pool.states) {
        U h = U(Hash{}(board)) ^ seed;
        h = (h ^ (h>>30)) * 0xbf58476d1ce4e5b9ULL;
        h = (h ^ (h>>27)) * 0x94d049bb133111ebULL;
        ranked.push_back({h^(h>>31),board});
    }
    auto n = std::min(size_t(8),ranked.size());
    std::partial_sort(ranked.begin(),ranked.begin()+n,ranked.end());
    std::vector<Baseline> roots;
    const bool side = pool.side;
    for (size_t i=0;i<n;++i) {
        const auto& b=ranked[i].board;
        State after=apply(b,parse_move(native));
        if (!viable(after,side)) return {native,0.};
        auto replies=responses(after,side);
        if (replies.empty()) return {native,0.};
        roots.push_back({b,observation(after,!side),balance(after,side),std::move(replies)});
    }
    std::pair<std::string,double> best{native,0.};
    moves(roots.front().parent,side,[&](Move m) {
        std::string name=uci(m);
        if (name==native) return;
        double gain=compare(roots,m,side);
        if (gain+1e-12>=.01 && (gain>best.second+1e-12 ||
            (std::abs(gain-best.second)<1e-12 && name<best.first))) best={name,gain};
    });
    return best;
}

int main() {
    initialize();
    int id,white,plies;
    U seed;
    std::cout<<std::setprecision(13);
    while (std::cin>>id>>white>>plies>>seed) {
        Pool pool(white,1024);
        pool.overflow_sample=512;
        pool.overflow_seed=seed;
        bool empty=false;
        for (int i=0;i<plies;++i) {
            std::string view,action;
            if (!(std::cin>>view>>action) || view.size()!=64) return 2;
            if (!empty && fb_observe(&pool,view.c_str(),0.)) {
                if (pool.error!="empty") throw std::runtime_error(pool.error);
                empty=true;
            }
            if (action=="-") continue;
            if (i%2!=int(!white)) return 2;
            if (i>=10) {
                auto pick=empty?std::make_pair(action,0.):choose(pool,action,seed+U(i)*0x9e3779b97f4a7c15ULL);
                std::cout<<id<<' '<<i<<' '<<action<<' '<<pick.first<<' '<<pick.second<<' '
                         <<(empty?0:pool.states.size())<<' '<<pool.overflow_updates<<'\n';
            }
            if (!empty && fb_move(&pool,action.c_str())) throw std::runtime_error(pool.error);
        }
    }
}

