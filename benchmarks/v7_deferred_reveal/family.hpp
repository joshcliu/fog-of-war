// A necessary condition on the contents of squares the player now sees.
// Full evidence and terminal legality are still tested before insertion.
static U mismatch(const State& s,const Evidence& e) {
    U changed=(s.colors[0]^e.colors[0])|(s.colors[1]^e.colors[1]);
    for(int k=0;k<6;++k) changed|=s.pieces[k]^e.pieces[k];
    return changed&e.known;
}
static U footprint(const State& parent,Move m,bool side) {
    U touched=bit(m.from)|bit(m.to);
    if((parent.pieces[5]&bit(m.from)) && std::abs(m.to-m.from)==2)
        touched|=bit((side?0:56)+(m.to>m.from?7:0))|bit((m.from+m.to)/2);
    if((parent.pieces[0]&bit(m.from)) && m.from%8!=m.to%8)
        touched|=bit(m.to+(side?-8:8));
    return touched;
}
static void keepFamilies(const Children& after,const std::string& view,bool side,Children& kept) {
    CompiledView evidence(view.c_str(),side);
    const auto own=after.own.value();
    kept.own=own;
    // Our piece at the accepted move's origin has the same type in every
    // compatible parent. It cannot have been captured on the hidden move.
    std::vector<U> required;
    required.reserve(after.parents.size());
    for(const auto& parent:after.parents)
        required.push_back(mismatch(parent,evidence)&~footprint(parent,own,side));
    OrderedRefs refs(kept,std::min(size_t(4000000),after.size()*2));
    for(auto ref:after.ordered){
        if(required[ref.parent]&~footprint(after.parents[ref.parent],ref.move(),!side))continue;
        auto b=after.board(ref);
        if(evidence.accepts(b,true,side))refs.add(b,ref);
    }
    refs.commit();
}

// Use the identical reveal kernel for reference arrays and deferred families.
// Rehydrate only one tile at a time when the bank is deferred.
template<class Range> static void nextReveal(const Range& range,const std::string& view,Pool& pool) {
    CompiledView evidence(view.c_str(),pool.side);
    std::unordered_set<State,Hash> kept;
    kept.reserve(std::min(pool.capacity,range.size()*2));
    std::array<State,SliderTile::width> scratch;
    for(size_t i=0;i<range.size();i+=SliderTile::width){
        const auto n=std::min(SliderTile::width,range.size()-i);
        const State* boards;
        if constexpr(std::is_same_v<Range,std::vector<State>>)boards=range.data()+i;
        else{
            for(size_t j=0;j<n;++j)scratch[j]=range[i+j];
            boards=scratch.data();
        }
        std::optional<SliderTile> tile;
        if(n==SliderTile::width)tile.emplace(boards,n);
        for(size_t j=0;j<n;++j){
            const auto& s=boards[j];U required=mismatch(s,evidence);
            auto emit=[&](Move m){
                if(required&~footprint(s,m,s.turn))return;
                auto child=::apply(s,m);
                if(evidence.accepts(child,true,!pool.side)){
                    kept.insert(child);
                    if(kept.size()>pool.capacity)throw std::runtime_error("outside below-cap protocol");
                }
            };
            if(tile)tileMoves(s,s.turn,[&](int f){return tile->destinations[f][j];},emit);
            else moves(s,s.turn,emit);
        }
    }
    if(kept.empty())throw std::runtime_error("empty reveal");
    pool.states.assign(kept.begin(),kept.end());
    pool.started=true;pool.pending=false;
}
