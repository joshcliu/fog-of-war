// Frozen RC1 provides the private belief, Fog rules and MultiPV leaf evaluator.
#include "belief.cpp"
#include "runtime.hpp"
using namespace obscuro;

struct Menu {
    std::vector<Move> moves;
    std::vector<State> next;
    Vec white;
    std::string signature;
    Menu(Evaluator& engine, const State& state) : moves(actions(state)) {
        for (auto m : moves) {
            next.push_back(::apply(state, m));
            signature += uci(m) + " ";
        }
        white=engine.children(state,moves,next);
    }
};

struct Branch {
    int arm, reply_group=-1;
    double mass, static_value;
    State board;
    std::string own_view;
    std::optional<Menu> replies;
};

struct ReplyGroup {
    Vec sums;
    std::vector<size_t> chosen;
};

inline U shuffle_key(U x) {
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

void forecast(const Pool& pool, Move risk, Move safe, bool me, U salt, Evaluator& engine) {
    double started=now();
    uint64_t prior_calls=engine.calls;
    std::array<std::vector<std::pair<U,size_t>>,2> partitions;
    const int sign=me?1:-1;
    for (size_t i=0;i<pool.states.size();++i) {
        const auto& board=pool.states[i];
        auto danger=[&](Move m){
            State child=::apply(board,m);
            U king=child.colors[me]&child.pieces[5];
            return attacked(child,__builtin_ctzll(king),!me);
        };
        if (danger(safe)) throw std::runtime_error("escape certificate disagrees");
        partitions[danger(risk)].emplace_back(shuffle_key(Hash{}(board)^salt),i);
    }
    if (partitions[1].empty()) throw std::runtime_error("missing exposed worlds");
    std::vector<Branch> branches;
    std::map<std::string,size_t> group_ids, own_ids;
    std::vector<ReplyGroup> groups;
    std::vector<std::pair<size_t,size_t>> sampled;
    for (const auto& partition:partitions) sampled.emplace_back(partition.size(),std::min(size_t(16),partition.size()));
    for (auto& partition:partitions) {
        if (partition.empty()) continue;
        const size_t take=std::min(size_t(16),partition.size());
        std::partial_sort(partition.begin(),partition.begin()+take,partition.end());
        const double weight=double(partition.size())/pool.states.size()/take;
        for (size_t i=0;i<take;++i) {
            const State& board=pool.states[partition[i].second];
            const std::vector<Move> first{risk,safe};
            std::vector<State> next{::apply(board,risk),::apply(board,safe)};
            auto initial=engine.children(board,first,next);
            for (int a=0;a<2;++a) {
                const State& child=next[a];
                Branch b{a,-1,weight,sign*initial[a],child,observation(child,me),std::nullopt};
                if (!terminal(child).has_value()) {
                    b.replies.emplace(engine,child);
                    const auto& menu=*b.replies;
                    std::string key=observation(board,!me)+observation(child,!me)+menu.signature;
                    auto [it,added]=group_ids.emplace(key,groups.size());
                    if (added) groups.push_back({Vec(menu.moves.size()),{}});
                    b.reply_group=int(it->second);
                    auto& sums=groups[it->second].sums;
                    for (size_t j=0;j<sums.size();++j) sums[j]+=weight*sign*menu.white[j];
                }
                branches.push_back(std::move(b));
            }
        }
    }
    for (auto& group:groups) {
        std::vector<size_t> order(group.sums.size());
        std::iota(order.begin(),order.end(),0);
        std::stable_sort(order.begin(),order.end(),[&](size_t i,size_t j){return group.sums[i]<group.sums[j];});
        order.resize(std::min(size_t(2),order.size()));
        group.chosen=std::move(order);
    }
    std::cout<<"{\"worlds\":"<<pool.states.size()<<",\"exposed\":"<<sampled[1].first
             <<",\"sampleSafe\":"<<sampled[0].second<<",\"sampleExposed\":"<<sampled[1].second<<",\"rows\":[";
    bool first=true;
    for (const auto& b:branches) {
        if (!first) std::cout<<',';
        first=false;
        std::cout<<"{\"arm\":"<<b.arm<<",\"mass\":"<<b.mass<<",\"static\":"<<b.static_value
                 <<",\"reply\":"<<b.reply_group<<",\"edges\":[";
        if (b.replies) {
            const auto& menu=*b.replies;
            bool first_edge=true;
            for (size_t i:groups[b.reply_group].chosen) {
                if (!first_edge) std::cout<<',';
                first_edge=false;
                const State& next=menu.next[i];
                std::cout<<"{\"move\":"<<quote(uci(menu.moves[i]))<<",\"quick\":"<<sign*menu.white[i];
                if (auto terminal_value=terminal(next)) {
                    std::cout<<",\"own\":-1,\"values\":["<<sign*(*terminal_value)<<"]}";
                } else {
                    Menu reply(engine,next);
                    std::string key=std::to_string(b.arm)+b.own_view+observation(next,me)+reply.signature;
                    const size_t id=own_ids.emplace(key,own_ids.size()).first->second;
                    if (!me) for (auto& x:reply.white) x=-x;
                    std::cout<<",\"own\":"<<id<<",\"values\":"<<array_json(reply.white)<<"}";
                }
            }
        }
        std::cout<<"]}";
    }
    std::cout<<"],\"calls\":"<<engine.calls-prior_calls<<",\"seconds\":"<<now()-started<<"}\n";
}

int main(int argc,char** argv) {
    try {
        if (argc!=5) return 2;
        const bool side=std::string(argv[1])=="white";
        Move risk=parse_move(argv[2]),safe=parse_move(argv[3]);
        initialize(); Pool pool(side,4000000);
        std::string line;
        while (std::getline(std::cin,line)) {
            if (line.size()==64) {
                if (fb_observe(&pool,line.c_str(),0.)) throw std::runtime_error(pool.error);
            } else if (line.rfind("move ",0)==0) {
                if (fb_move(&pool,line.substr(5).c_str())) throw std::runtime_error(pool.error);
            } else throw std::runtime_error("unknown private message");
        }
        if (pool.states.empty() || pool.overflow_updates) throw std::runtime_error("unpruned exact set required");
        for (auto m:{risk,safe}) {
            bool legal=false;
            moves(pool.states.front(),side,[&](Move a){legal|=uci(a)==uci(m);});
            if (!legal) throw std::runtime_error("private move absent");
        }
        std::cout<<std::setprecision(17);
        for (U salt:{0x1a7cc8545dda016eULL,0x951c44d43871ff9eULL}) {
            Evaluator engine(argv[4]);
            forecast(pool,risk,safe,side,salt,engine);
        }
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
