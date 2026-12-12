// Included after the frozen board and runtime definitions, inside namespace obscuro.
struct SuffixOperation {
    std::optional<Move> move;
    std::optional<Evidence> observation;
};

struct SuffixRecovery {
    std::vector<State> anchors;
    std::vector<SuffixOperation> suffix;
    bool started=false, pending=false;
    uint64_t attempts=0, successes=0, visited=0;
    size_t found=0;
    double elapsed=0.;

    void checkpoint(const Pool& live) {
        if(live.overflow_updates || live.states.size()>4096)return;
        anchors=live.states;
        started=live.started;
        pending=live.pending;
        suffix.clear();
    }

    // Anchor phase determines whether each observation follows our move, an
    // unknown enemy move, or the initial board. Commit only complete endpoints.
    bool recover(Pool& live,double end,RNG& rng) {
        attempts++;
        double begin=now();
        std::unordered_set<State,Hash> endpoints;
        std::vector<std::unordered_set<State,Hash>> seen(suffix.size());
        size_t memoized=0;
        std::function<void(const State&,size_t,bool,bool)> walk =
            [&](const State& s,size_t at,bool active,bool own_pending) {
                if(now()>=end || endpoints.size()>=256)return;
                ++visited;
                if(at==suffix.size()){endpoints.insert(s);return;}
                if(memoized<65536){
                    if(!seen[at].insert(s).second)return;
                    ++memoized;
                }
                const auto& op=suffix[at];
                if(op.move){
                    moves(s,s.turn,[&](Move m){
                        if(m.from==op.move->from && m.to==op.move->to && m.promotion==op.move->promotion)walk(::apply(s,m),at+1,active,true);
                    });
                    return;
                }
                auto advance=[&](const State& child,bool test,bool mover) {
                    if(child.halfmove<100 && (!test||survived(child,mover)) &&
                       op.observation->matches(child))walk(child,at+1,true,false);
                };
                if(active&&!own_pending){
                    auto alternatives=actions(s);
                    std::shuffle(alternatives.begin(),alternatives.end(),rng);
                    for(auto m:alternatives){
                        if(endpoints.size()>=256 || now()>=end)break;
                        advance(::apply(s,m),true,!live.side);
                    }
                }else advance(s,own_pending,live.side);
            };
        for(auto i:sample_indices(anchors.size(),anchors.size(),rng)){
            if(now()>=end || endpoints.size()>=256)break;
            walk(anchors[i],0,started,pending);
        }
        found=endpoints.size();
        elapsed=now()-begin;
        if(!found)return false;
        // This is only called at an observation endpoint.
        live.states.assign(endpoints.begin(),endpoints.end());
        live.pending=false;
        live.started=true;
        live.error.clear();
        ++successes;
        return true;
    }
};
