// The class represents every distinct halfmove value, including future draw outcomes.
using ClockMask=__uint128_t;
constexpr ClockMask live_clocks=(ClockMask(1)<<100)-1;
int clock_count(ClockMask bits){
    return __builtin_popcountll(U(bits))+__builtin_popcountll(U(bits>>64));
}
template<class F> void visit_clocks(State s,ClockMask bits,F visit){
    for(int off:{0,64}){
        U part=U(bits>>off);
        while(part){s.halfmove=off+pop(part);visit(s);}
    }
}
struct ClockGroups{
    std::unordered_map<State,ClockMask,Hash> by_board;
    size_t worlds=0;
    void add(State state,ClockMask bits){
        if(!bits)return;
        state.halfmove=0;
        auto& existing=by_board[state];
        worlds+=clock_count(bits&~existing);existing|=bits;
    }
    template<class F> void drain(F visit){
        while(!by_board.empty()){
            auto node=by_board.extract(by_board.begin());
            visit(node.key(),node.mapped());
        }
        decltype(by_board){}.swap(by_board);
    }
};
bool clock_groups_enabled(){
    static const bool on=[](){auto p=std::getenv("FOGITOS_CLOCK_GROUPS");return p && std::string(p)=="1";}();
    return on;
}
ClockMask next_clocks(ClockMask before,bool reset){
    return reset?ClockMask(1):((before<<1)&live_clocks);
}
int observe_grouped(Pool& pool,const Evidence& ev,size_t world_cap){
    ClockGroups parents,children;
    parents.by_board.reserve(pool.states.size());
    for(const State& s:pool.states){
        if(s.halfmove<0||s.halfmove>=100)throw std::runtime_error("nonlive source clock");
        parents.add(s,ClockMask(1)<<s.halfmove);
    }
    bool sampled=false;
    CompatibleSample sample{pool.overflow_sample+pool.spare_limit,pool.overflow_seed+pool.overflow_updates*0x9e3779b97f4a7c15ULL,{}};
    pool.generated=0;
    auto rank=[&](State s,ClockMask bits){visit_clocks(s,bits,[&](const State& child){sample.offer(child);});};
    parents.drain([&](const State& s,ClockMask clocks){
        const int multiplicity=clock_count(clocks);
        moves(s,s.turn,[&](Move move){
            pool.generated+=multiplicity;
            State child=apply(s,move);
            auto output_clocks=next_clocks(clocks,child.halfmove==0);
            if(!output_clocks || !survived(child,s.turn) || !ev.matches(child))return;
            if(sampled){rank(child,output_clocks);return;}
            children.add(child,output_clocks);
            if(children.by_board.size()>pool.capacity || children.worlds>world_cap){
                children.drain(rank);sampled=true;
            }
        });
    });
    std::vector<State> committed;
    if(sampled){
        std::vector<State> spare;
        committed.reserve(std::min(pool.overflow_sample,sample.kept.size()));
        spare.reserve(sample.kept.size()-std::min(pool.overflow_sample,sample.kept.size()));
        for(const RankedBoard& entry:sample.kept){
            if(committed.size()<pool.overflow_sample)committed.push_back(entry.board);
            else spare.push_back(entry.board);
        }
        if(pool.spare_limit)pool.spare_boards.swap(spare);
        ++pool.overflow_updates;
    }else{
        committed.reserve(children.worlds);
        children.drain([&](State board,ClockMask clocks){
            visit_clocks(board,clocks,[&](const State& b){committed.push_back(b);});
        });
    }
    if(committed.empty())throw std::runtime_error("empty");
    pool.states.swap(committed);pool.started=true;pool.pending=false;pool.error.clear();return 0;
}
int filter_large_own_observation(Pool& pool,const Evidence& ev){
    std::vector<State> live;live.reserve(pool.states.size());pool.generated=0;
    // fb_move committed a deduplicated set. This observation can only remove boards.
    for(const State& s:pool.states){
        ++pool.generated;
        if(s.halfmove<100 && (!pool.pending || survived(s,pool.side)) && ev.matches(s))live.push_back(s);
    }
    if(live.empty())throw std::runtime_error("empty");
    pool.states.swap(live);pool.started=true;pool.pending=false;pool.error.clear();return 0;
}
